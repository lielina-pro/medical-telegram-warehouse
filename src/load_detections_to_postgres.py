"""
Task 3 (step 2) — Load YOLO detection results CSV into Postgres.

Truncates and reloads raw.image_detections from
data/processed/yolo_detections.csv every run. Unlike the message loader,
this uses truncate-and-reload rather than upsert: detections are fully
recomputed from the current set of images each time the script runs (there
is no stable per-row natural key, since one image can have multiple
detections of the same class).

Run with: python -m src.load_detections_to_postgres
"""

import csv
import logging
import os
from pathlib import Path

import psycopg2
from psycopg2.extras import execute_values
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
CSV_PATH = BASE_DIR / "data" / "processed" / "yolo_detections.csv"
LOGS_DIR = BASE_DIR / "logs"
LOGS_DIR.mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    handlers=[
        logging.FileHandler(LOGS_DIR / "load_detections_to_postgres.log", encoding="utf-8"),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger("load_detections_to_postgres")

DB_CONFIG = {
    "host": os.getenv("POSTGRES_HOST_LOCAL", "localhost"),
    "port": os.getenv("POSTGRES_PORT", "5432"),
    "dbname": os.getenv("POSTGRES_DB", "medical_warehouse"),
    "user": os.getenv("POSTGRES_USER", "postgres"),
    "password": os.getenv("POSTGRES_PASSWORD", "postgres"),
}

CREATE_SCHEMA_SQL = "CREATE SCHEMA IF NOT EXISTS raw;"

CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS raw.image_detections (
    message_id        BIGINT,
    channel_name       TEXT,
    image_path         TEXT,
    detected_class      TEXT,
    confidence_score    NUMERIC(5,4),
    image_category      TEXT,
    loaded_at          TIMESTAMP DEFAULT now()
);
"""

TRUNCATE_SQL = "TRUNCATE TABLE raw.image_detections;"

INSERT_SQL = """
INSERT INTO raw.image_detections
    (message_id, channel_name, image_path, detected_class, confidence_score, image_category)
VALUES %s;
"""


def load_rows():
    if not CSV_PATH.exists():
        logger.warning("CSV not found at %s — run `python -m src.yolo_detect` first.", CSV_PATH)
        return []

    rows = []
    with open(CSV_PATH, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for r in reader:
            rows.append((
                int(r["message_id"]),
                r["channel_name"],
                r["image_path"],
                r["detected_class"],
                float(r["confidence_score"]),
                r["image_category"],
            ))
    return rows


def main():
    rows = load_rows()
    if not rows:
        logger.warning("No rows to load.")
        return

    conn = psycopg2.connect(**DB_CONFIG)
    try:
        with conn.cursor() as cur:
            cur.execute(CREATE_SCHEMA_SQL)
            cur.execute(CREATE_TABLE_SQL)
            cur.execute(TRUNCATE_SQL)
            execute_values(cur, INSERT_SQL, rows, page_size=500)
        conn.commit()
        logger.info(
            "Loaded %d detection rows into raw.image_detections (table truncated first).",
            len(rows),
        )
    except Exception as e:
        conn.rollback()
        logger.error("Failed to load detections: %s", e)
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()
