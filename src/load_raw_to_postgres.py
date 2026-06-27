"""
Task 2 (step 1) — Load raw JSON files from the data lake into Postgres.

Creates schema `raw` and table `raw.telegram_messages` with all scraped
fields, untouched (cleaning/casting happens later in dbt staging models).

Run with: python -m src.load_raw_to_postgres
"""

import json
import logging
import os
from pathlib import Path

import psycopg2
from psycopg2.extras import execute_values
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
MESSAGES_DIR = BASE_DIR / "data" / "raw" / "telegram_messages"
LOGS_DIR = BASE_DIR / "logs"
LOGS_DIR.mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    handlers=[
        logging.FileHandler(LOGS_DIR / "load_raw_to_postgres.log", encoding="utf-8"),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger("load_raw_to_postgres")

DB_CONFIG = {
    "host": os.getenv("POSTGRES_HOST_LOCAL", "localhost"),
    "port": os.getenv("POSTGRES_PORT", "5432"),
    "dbname": os.getenv("POSTGRES_DB", "medical_warehouse"),
    "user": os.getenv("POSTGRES_USER", "postgres"),
    "password": os.getenv("POSTGRES_PASSWORD", "postgres"),
}

CREATE_SCHEMA_SQL = "CREATE SCHEMA IF NOT EXISTS raw;"

CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS raw.telegram_messages (
    message_id    BIGINT,
    channel_name  TEXT,
    message_date  TIMESTAMP,
    message_text  TEXT,
    has_media     BOOLEAN,
    image_path    TEXT,
    views         INTEGER,
    forwards      INTEGER,
    loaded_at     TIMESTAMP DEFAULT now(),
    PRIMARY KEY (message_id, channel_name)
);
"""

UPSERT_SQL = """
INSERT INTO raw.telegram_messages
    (message_id, channel_name, message_date, message_text, has_media, image_path, views, forwards)
VALUES %s
ON CONFLICT (message_id, channel_name) DO UPDATE SET
    message_date = EXCLUDED.message_date,
    message_text = EXCLUDED.message_text,
    has_media     = EXCLUDED.has_media,
    image_path    = EXCLUDED.image_path,
    views         = EXCLUDED.views,
    forwards      = EXCLUDED.forwards,
    loaded_at     = now();
"""


def find_json_files():
    return sorted(MESSAGES_DIR.glob("*/*.json"))


def load_records(json_files):
    records = []
    for path in json_files:
        with open(path, "r", encoding="utf-8") as f:
            try:
                data = json.load(f)
            except json.JSONDecodeError as e:
                logger.error("Skipping unreadable file %s: %s", path, e)
                continue
        for r in data:
            records.append((
                r.get("message_id"),
                r.get("channel_name"),
                r.get("message_date"),
                r.get("message_text"),
                r.get("has_media"),
                r.get("image_path"),
                r.get("views"),
                r.get("forwards"),
            ))
    return records


def main():
    json_files = find_json_files()
    if not json_files:
        logger.warning("No JSON files found under %s — run the scraper first.", MESSAGES_DIR)
        return

    logger.info("Found %d JSON files.", len(json_files))
    records = load_records(json_files)
    logger.info("Parsed %d message records.", len(records))

    if not records:
        logger.warning("No records to load.")
        return

    conn = psycopg2.connect(**DB_CONFIG)
    try:
        with conn.cursor() as cur:
            cur.execute(CREATE_SCHEMA_SQL)
            cur.execute(CREATE_TABLE_SQL)
            execute_values(cur, UPSERT_SQL, records, page_size=500)
        conn.commit()
        logger.info("Loaded/upserted %d records into raw.telegram_messages.", len(records))
    except Exception as e:
        conn.rollback()
        logger.error("Failed to load records: %s", e)
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()
