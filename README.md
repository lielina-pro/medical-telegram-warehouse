# Medical Telegram Warehouse

End-to-end ELT data platform for Ethiopian medical/pharmaceutical Telegram
channels — built for the 10 Academy Week 8 challenge.

**Pipeline:** Telegram (Telethon) → Data Lake (JSON) → PostgreSQL (raw) →
dbt (staging → star schema marts) → YOLOv8 enrichment → FastAPI →
Dagster orchestration.

## Project Structure

```
medical-telegram-warehouse/
├── data/raw/                  # Data lake: JSON messages + downloaded images
├── medical_warehouse/         # dbt project (staging + marts models)
├── src/                       # Scraper, loader, YOLO detection scripts
├── api/                       # FastAPI analytical API
├── tests/                     # Unit tests
├── logs/                      # Scraping/pipeline logs
└── scripts/                   # One-off / orchestration helper scripts
```

## Setup

### 1. Clone & configure secrets

```bash
cp .env.example .env
# Edit .env: add your Telegram API credentials (see step 2) and DB creds
```

### 2. Get Telegram API credentials

1. Go to https://my.telegram.org and log in with your phone number.
2. Click **API Development Tools**.
3. Create an app (any name/description works) — you'll get an `api_id`
   and `api_hash`.
4. Put these in `.env` as `TELEGRAM_API_ID` / `TELEGRAM_API_HASH`, and your
   phone number (international format) as `TELEGRAM_PHONE`.

> The first time the scraper runs, Telethon will text/call you a login
> code — enter it when prompted in the terminal. This creates a local
> `.session` file so you won't be asked again.

### 3. Start Postgres

```bash
docker compose up -d postgres
```

### 4. Install dependencies (local, for running scripts/dbt outside Docker)

```bash
python -m venv .venv
source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 5. Run the scraper (Task 1)

```bash
python -m src.scraper
```

Raw JSON lands in `data/raw/telegram_messages/YYYY-MM-DD/<channel>.json`,
images in `data/raw/images/<channel>/<message_id>.jpg`, logs in `logs/`.

### 6. Load raw data into Postgres + run dbt (Task 2)

```bash
python -m src.load_raw_to_postgres
cd medical_warehouse
dbt run
dbt test
dbt docs generate && dbt docs serve
```

## Star Schema

- `dim_channels` — one row per Telegram channel
- `dim_dates` — date dimension for time-based analysis
- `fct_messages` — one row per message, FK to both dimensions
- `fct_image_detections` — YOLO detection results, FK to `fct_messages`

(Diagram to be added in the interim report.)

## Status

- [ ] Task 1 — Scraping & Data Lake
- [ ] Task 2 — dbt Star Schema
- [ ] Task 3 — YOLO Enrichment
- [ ] Task 4 — FastAPI
- [ ] Task 5 — Dagster Orchestration
