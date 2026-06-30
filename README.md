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
```

Then point dbt at your local Postgres. Copy `medical_warehouse/profiles.yml` to
the path dbt expects (`~/.dbt/profiles.yml` on Mac/Linux, or
`C:\Users\<you>\.dbt\profiles.yml` on Windows) — or just run dbt with
`--profiles-dir` pointing at this folder directly:

```bash
cd medical_warehouse
dbt run --profiles-dir .
dbt test --profiles-dir .
dbt docs generate --profiles-dir . && dbt docs serve --profiles-dir .
```

### 7. Run YOLOv8 object detection + load results (Task 3)

```bash
python -m src.yolo_detect
```

This scans every image in `data/raw/images/`, runs YOLOv8n detection on
each one, classifies it (`promotional` / `product_display` / `lifestyle` /
`other`), and writes `data/processed/yolo_detections.csv`. First run
downloads the ~6MB `yolov8n.pt` weights automatically. Then load the
results and rebuild dbt:

```bash
python -m src.load_detections_to_postgres
cd medical_warehouse
dbt run --profiles-dir .
dbt test --profiles-dir .
```

### 8. Run the analytical API (Task 4)

```bash
uvicorn api.main:app --reload
```

Interactive docs at http://127.0.0.1:8000/docs. Four endpoints, all reading
from the dbt marts:

- `GET /api/reports/top-products?limit=10` — keyword-frequency proxy for most-mentioned products/terms
- `GET /api/channels/{channel_name}/activity` — per-channel stats + recent daily posting trend
- `GET /api/search/messages?query=paracetamol&limit=20` — keyword search over message text
- `GET /api/reports/visual-content` — YOLOv8 image-category breakdown overall and per channel

### 9. Run the orchestrated pipeline (Task 5)

```bash
dagster dev -f pipeline.py
```

UI at http://localhost:3000. This wires the entire pipeline into one
Dagster job with a real dependency graph (not just a linear chain):

```
scrape_telegram_data
      |
      +--> load_raw_to_postgres -----+
      |                              v
      +--> run_yolo_enrichment -----> run_dbt_transformations
```

`run_dbt_transformations` only fires once **both** raw tables
(`raw.telegram_messages` and `raw.image_detections`) are loaded, since
`fct_image_detections` needs both. A daily schedule (`0 2 * * *` UTC) is
defined but disabled by default — turn it on from the Dagster UI's
Overview → Schedules tab. A run-failure sensor logs an alert on any failed
run (see `pipeline.py` for where to wire in a real Slack/email webhook).

To run it: open the UI, click into the `medical_warehouse_pipeline` job,
and click **Launch Run** — watch each op execute in order in the run view.

## Star Schema

- `dim_channels` — one row per Telegram channel, with aggregate activity stats
  (total messages, media count, views, forwards, first/last message date)
- `dim_dates` — full date spine covering every day in the scraped range, with
  year/month/day/weekday breakdowns and a `YYYYMMDD` integer surrogate key
- `fct_messages` — one row per message, FK to both dimensions, with text,
  media flag, image path, views, and forwards
- `fct_image_detections` — one row per YOLOv8-detected object, FK to
  `fct_messages` (via `message_id`), `dim_channels`, and `dim_dates`

All staging/marts models and 32 dbt data tests have been validated end-to-end
against a real Postgres instance — `dbt run` and `dbt test` both pass clean.

## Task 3 Notes — Object Detection Classification Scheme

YOLOv8n is trained on COCO, which has no pharmacy/cosmetics-specific
classes. "Product" presence is approximated using COCO classes that
resemble packaged goods (`bottle`, `cup`, `vase`, `wine glass`). Each image
is classified as:

- **promotional** — person + product detected (someone holding/showing an item)
- **product_display** — product detected, no person
- **lifestyle** — person detected, no product
- **other** — neither detected

This is a known limitation of general-purpose pretrained models on
domain-specific imagery — worth discussing in the final report's analysis
section alongside whether promotional posts get more views than
product_display posts, and which channels lean more visual.

## Status

- [x] Task 1 — Scraping & Data Lake
- [x] Task 2 — dbt Star Schema
- [x] Task 3 — YOLO Enrichment
- [x] Task 4 — FastAPI
- [x] Task 5 — Dagster Orchestration
