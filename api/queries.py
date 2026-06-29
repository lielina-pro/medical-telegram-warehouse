"""
Query functions backing each API endpoint.

Kept separate from api/main.py so the SQL/aggregation logic can be tested
independently of the FastAPI route layer.
"""

import re
from collections import Counter

from sqlalchemy import text
from sqlalchemy.orm import Session

# Common English stopwords plus a few Telegram-specific noise tokens.
# NOTE: this is a simple word-frequency heuristic, not a trained NER or
# product-extraction model — see the report for this limitation. Channel
# text also includes Amharic (Ethiopic script); no Amharic stopword list
# is applied here, so Amharic terms are counted as-is.
STOPWORDS = {
    "the", "and", "for", "are", "with", "this", "that", "from", "you", "your",
    "have", "has", "will", "can", "all", "our", "more", "now", "new", "get",
    "out", "not", "was", "but", "they", "their", "what", "when", "how", "who",
    "amp", "https", "http", "www", "com", "via", "into", "per", "etc", "any",
    "available", "price", "contact", "call", "order", "info", "channel",
    "telegram", "join", "link", "click", "here", "today", "day", "days",
    "use", "used", "using", "one", "two", "than", "then", "also", "just",
    "ብር", "ላይ", "እና",  # a few extremely common Amharic function words
}

WORD_PATTERN = re.compile(r"[A-Za-z\u1200-\u137F]{3,}")


def get_top_products(db: Session, limit: int = 10):
    """Word-frequency count across all message text, as a 'top products' proxy."""
    rows = db.execute(text(
        "select message_text from public_marts.fct_messages "
        "where message_text is not null and message_text != ''"
    )).fetchall()

    counter = Counter()
    for (message_text,) in rows:
        words = WORD_PATTERN.findall(message_text.lower())
        seen_in_this_message = set()
        for w in words:
            if w in STOPWORDS:
                continue
            seen_in_this_message.add(w)
        counter.update(seen_in_this_message)

    return [{"term": term, "mentions": count} for term, count in counter.most_common(limit)]


def get_channel_activity(db: Session, channel_name: str):
    """Aggregate stats + recent daily posting trend for one channel."""
    channel_row = db.execute(text(
        "select channel_name, total_messages, total_media_messages, "
        "total_views, total_forwards, first_message_date, last_message_date "
        "from public_marts.dim_channels where channel_name = :channel_name"
    ), {"channel_name": channel_name}).fetchone()

    if channel_row is None:
        return None

    daily_rows = db.execute(text(
        "select d.date_day, count(*) as message_count "
        "from public_marts.fct_messages f "
        "join public_marts.dim_dates d on f.date_key = d.date_key "
        "join public_marts.dim_channels c on f.channel_key = c.channel_key "
        "where c.channel_name = :channel_name "
        "group by d.date_day "
        "order by d.date_day desc "
        "limit 30"
    ), {"channel_name": channel_name}).fetchall()

    total_messages = channel_row.total_messages
    avg_views = (channel_row.total_views / total_messages) if total_messages else 0.0

    return {
        "channel_name": channel_row.channel_name,
        "total_messages": channel_row.total_messages,
        "total_media_messages": channel_row.total_media_messages,
        "total_views": channel_row.total_views,
        "total_forwards": channel_row.total_forwards,
        "first_message_date": str(channel_row.first_message_date) if channel_row.first_message_date else None,
        "last_message_date": str(channel_row.last_message_date) if channel_row.last_message_date else None,
        "avg_views_per_message": round(avg_views, 2),
        "recent_activity": [
            {"date": str(r.date_day), "message_count": r.message_count} for r in daily_rows
        ],
    }


def search_messages(db: Session, query: str, limit: int = 20):
    """Case-insensitive substring search over message text."""
    rows = db.execute(text(
        "select f.message_id, c.channel_name, f.message_date, f.message_text, f.views, f.forwards "
        "from public_marts.fct_messages f "
        "join public_marts.dim_channels c on f.channel_key = c.channel_key "
        "where f.message_text ilike :pattern "
        "order by f.message_date desc "
        "limit :limit"
    ), {"pattern": f"%{query}%", "limit": limit}).fetchall()

    return [
        {
            "message_id": r.message_id,
            "channel_name": r.channel_name,
            "message_date": str(r.message_date),
            "message_text": r.message_text,
            "views": r.views,
            "forwards": r.forwards,
        }
        for r in rows
    ]


def get_visual_content_stats(db: Session):
    """Overall and per-channel breakdown of YOLO image categories."""
    by_category_rows = db.execute(text(
        "select image_category, count(distinct message_id) as images "
        "from public_marts.fct_image_detections "
        "group by image_category"
    )).fetchall()

    by_channel_rows = db.execute(text(
        "select c.channel_name, d.image_category, count(distinct d.message_id) as images "
        "from public_marts.fct_image_detections d "
        "join public_marts.dim_channels c on d.channel_key = c.channel_key "
        "group by c.channel_name, d.image_category"
    )).fetchall()

    by_category = {row.image_category: row.images for row in by_category_rows}
    total_images = sum(by_category.values())

    channel_map = {}
    for row in by_channel_rows:
        entry = channel_map.setdefault(row.channel_name, {
            "channel_name": row.channel_name,
            "total_images": 0,
            "promotional": 0,
            "product_display": 0,
            "lifestyle": 0,
            "other": 0,
        })
        entry[row.image_category] = row.images
        entry["total_images"] += row.images

    return {
        "total_images_analyzed": total_images,
        "by_category": by_category,
        "by_channel": list(channel_map.values()),
    }
