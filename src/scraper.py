"""
Task 1 — Telegram scraper.

Scrapes messages + photos from public Telegram channels and writes them
into a partitioned data lake:

    data/raw/telegram_messages/YYYY-MM-DD/<channel>.json
    data/raw/images/<channel>/<message_id>.jpg

Run with:  python -m src.scraper
"""

import asyncio
import json
import logging
import os
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from telethon import TelegramClient
from telethon.errors import FloodWaitError
from telethon.tl.types import MessageMediaPhoto

load_dotenv()

API_ID = os.getenv("TELEGRAM_API_ID")
API_HASH = os.getenv("TELEGRAM_API_HASH")
PHONE = os.getenv("TELEGRAM_PHONE")

# Add more channels here from https://et.tgstat.com/medicine as you find them.
CHANNELS = [
    "CheMed123",
    "lobelia4cosmetics",
    "tikvahpharma",
]

# How many of the most recent messages to pull per channel per run.
# Raise this once the pipeline is working end-to-end.
MESSAGE_LIMIT = int(os.getenv("SCRAPE_MESSAGE_LIMIT", "500"))

BASE_DIR = Path(__file__).resolve().parent.parent
MESSAGES_DIR = BASE_DIR / "data" / "raw" / "telegram_messages"
IMAGES_DIR = BASE_DIR / "data" / "raw" / "images"
LOGS_DIR = BASE_DIR / "logs"
LOGS_DIR.mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    handlers=[
        logging.FileHandler(
            LOGS_DIR / f"scrape_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log",
            encoding="utf-8",
        ),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger("telegram_scraper")


async def scrape_channel(client: TelegramClient, channel_username: str, limit: int = MESSAGE_LIMIT):
    """Scrape one channel's messages + photos, partitioned by message date."""
    messages_by_date = defaultdict(list)
    message_count = 0
    image_count = 0

    try:
        entity = await client.get_entity(channel_username)
    except Exception as e:
        logger.error("[%s] Could not resolve channel: %s", channel_username, e)
        return

    logger.info("[%s] Starting scrape (limit=%d)...", channel_username, limit)

    try:
        async for message in client.iter_messages(entity, limit=limit):
            message_count += 1
            date_str = message.date.strftime("%Y-%m-%d")

            has_media = message.media is not None
            image_path = None

            if has_media and isinstance(message.media, MessageMediaPhoto):
                channel_img_dir = IMAGES_DIR / channel_username
                channel_img_dir.mkdir(parents=True, exist_ok=True)
                full_image_path = channel_img_dir / f"{message.id}.jpg"

                if full_image_path.exists():
                    image_path = str(full_image_path.relative_to(BASE_DIR))
                    image_count += 1
                else:
                    try:
                        await client.download_media(message.media, file=str(full_image_path))
                        image_path = str(full_image_path.relative_to(BASE_DIR))
                        image_count += 1
                    except FloodWaitError as fwe:
                        logger.warning(
                            "[%s] Flood wait %ss downloading image for msg %s",
                            channel_username, fwe.seconds, message.id,
                        )
                        await asyncio.sleep(fwe.seconds)
                    except Exception as e:
                        logger.error(
                            "[%s] Failed to download image for msg %s: %s",
                            channel_username, message.id, e,
                        )

            messages_by_date[date_str].append({
                "message_id": message.id,
                "channel_name": channel_username,
                "message_date": message.date.isoformat(),
                "message_text": message.message or "",
                "has_media": has_media,
                "image_path": image_path,
                "views": getattr(message, "views", None),
                "forwards": getattr(message, "forwards", None),
            })

    except FloodWaitError as fwe:
        logger.warning("[%s] Flood wait %ss. Sleeping then stopping this run.", channel_username, fwe.seconds)
        await asyncio.sleep(fwe.seconds)
    except Exception as e:
        logger.error("[%s] Error during scraping: %s", channel_username, e)

    _write_partitioned_json(channel_username, messages_by_date)

    logger.info(
        "[%s] Done. %d messages seen, %d images on disk.",
        channel_username, message_count, image_count,
    )


def _write_partitioned_json(channel_username: str, messages_by_date: dict):
    """Write/merge messages into data/raw/telegram_messages/YYYY-MM-DD/<channel>.json."""
    for date_str, records in messages_by_date.items():
        date_dir = MESSAGES_DIR / date_str
        date_dir.mkdir(parents=True, exist_ok=True)
        out_path = date_dir / f"{channel_username}.json"

        existing = []
        if out_path.exists():
            with open(out_path, "r", encoding="utf-8") as f:
                existing = json.load(f)

        existing_ids = {r["message_id"] for r in existing}
        merged = existing + [r for r in records if r["message_id"] not in existing_ids]

        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(merged, f, ensure_ascii=False, indent=2)


async def main():
    if not API_ID or not API_HASH:
        logger.error("Missing TELEGRAM_API_ID / TELEGRAM_API_HASH in .env — see README setup step 2.")
        return

    client = TelegramClient("telegram_scraper_session", int(API_ID), API_HASH)
    await client.start(phone=PHONE)

    for channel in CHANNELS:
        await scrape_channel(client, channel)

    await client.disconnect()
    logger.info("All channels scraped.")


if __name__ == "__main__":
    asyncio.run(main())
