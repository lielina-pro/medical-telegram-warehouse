"""
Task 5 — Dagster orchestration for the medical Telegram data pipeline.

Wires the existing scripts (src/scraper.py, src/load_raw_to_postgres.py,
src/yolo_detect.py, src/load_detections_to_postgres.py) and the dbt project
into a single scheduled, observable Dagster job.

Job graph:

    scrape_telegram_data
          |
          +--> load_raw_to_postgres -----+
          |                              v
          +--> run_yolo_enrichment -----> run_dbt_transformations

Both load_raw_to_postgres and run_yolo_enrichment depend on the scrape
having produced fresh data (messages for the former, downloaded images for
the latter). run_dbt_transformations only runs once BOTH raw tables
(raw.telegram_messages and raw.image_detections) are populated, since
fct_image_detections needs both to build.

Launch with:  dagster dev -f pipeline.py
UI at:        http://localhost:3000
"""

import asyncio
import subprocess
from pathlib import Path

from dagster import (
    Definitions,
    Failure,
    OpExecutionContext,
    RunFailureSensorContext,
    ScheduleDefinition,
    job,
    op,
    run_failure_sensor,
)

BASE_DIR = Path(__file__).resolve().parent
DBT_DIR = BASE_DIR / "medical_warehouse"


@op
def scrape_telegram_data(context: OpExecutionContext) -> bool:
    """Task 1 — run the Telegram scraper, populating the JSON/image data lake."""
    from src.scraper import main as scraper_main

    context.log.info("Starting Telegram scrape...")
    asyncio.run(scraper_main())
    context.log.info("Scrape complete.")
    return True


@op
def load_raw_to_postgres(context: OpExecutionContext, start: bool) -> bool:
    """Task 2 — load scraped JSON messages into raw.telegram_messages."""
    from src.load_raw_to_postgres import main as load_main

    context.log.info("Loading raw messages into Postgres...")
    load_main()
    context.log.info("Raw message load complete.")
    return True


@op
def run_yolo_enrichment(context: OpExecutionContext, start: bool) -> bool:
    """Task 3 — run YOLOv8 detection on scraped images and load results."""
    from src.yolo_detect import main as yolo_main
    from src.load_detections_to_postgres import main as load_detections_main

    context.log.info("Running YOLOv8 object detection...")
    yolo_main()
    context.log.info("Loading detection results into Postgres...")
    load_detections_main()
    context.log.info("YOLO enrichment complete.")
    return True


@op
def run_dbt_transformations(
    context: OpExecutionContext, messages_loaded: bool, detections_loaded: bool
) -> bool:
    """Task 2/3 — run dbt to (re)build the full star schema, then test it."""
    context.log.info("Running dbt models...")
    result = subprocess.run(
        ["dbt", "run", "--profiles-dir", "."],
        cwd=str(DBT_DIR),
        capture_output=True,
        text=True,
    )
    context.log.info(result.stdout)
    if result.returncode != 0:
        context.log.error(result.stderr)
        raise Failure(description="dbt run failed — see logs above.")

    context.log.info("Running dbt tests...")
    test_result = subprocess.run(
        ["dbt", "test", "--profiles-dir", "."],
        cwd=str(DBT_DIR),
        capture_output=True,
        text=True,
    )
    context.log.info(test_result.stdout)
    if test_result.returncode != 0:
        context.log.error(test_result.stderr)
        raise Failure(description="dbt test failed — see logs above.")

    context.log.info("dbt run + test complete.")
    return True


@job
def medical_warehouse_pipeline():
    """Full ELT pipeline: scrape -> load -> enrich -> transform."""
    scraped = scrape_telegram_data()
    messages_loaded = load_raw_to_postgres(scraped)
    detections_loaded = run_yolo_enrichment(scraped)
    run_dbt_transformations(messages_loaded, detections_loaded)


daily_schedule = ScheduleDefinition(
    name="daily_pipeline_schedule",
    job=medical_warehouse_pipeline,
    cron_schedule="0 2 * * *",  # 02:00 UTC daily
    execution_timezone="UTC",
)


@run_failure_sensor(monitored_jobs=[medical_warehouse_pipeline])
def pipeline_failure_alert(context: RunFailureSensorContext):
    """
    Failure alert hook.

    Logs a clearly-flagged error when the pipeline fails. In a production
    setup this would POST to a Slack webhook or send an email — left as a
    structured log here since this project has no alerting credentials
    configured, but the hook point is wired up and ready to extend.
    """
    context.log.error(
        f"ALERT: Pipeline run {context.dagster_run.run_id} failed. "
        f"Error: {context.failure_event.message}"
    )


defs = Definitions(
    jobs=[medical_warehouse_pipeline],
    schedules=[daily_schedule],
    sensors=[pipeline_failure_alert],
)
