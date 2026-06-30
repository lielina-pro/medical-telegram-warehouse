"""
Structural tests for the Dagster pipeline definition.

These validate the job graph, schedule, and sensor are wired up correctly
WITHOUT actually executing the ops — running them for real requires live
Telegram credentials, a populated Postgres instance, and the YOLO model
weights, none of which belong in a unit test. Use `dagster dev -f
pipeline.py` and the Dagster UI to test real execution.
"""

from pipeline import defs


def test_pipeline_job_exists():
    job_names = [j.name for j in defs.get_all_job_defs()]
    assert "medical_warehouse_pipeline" in job_names


def test_pipeline_has_all_four_ops():
    job = defs.get_job_def("medical_warehouse_pipeline")
    op_names = {node.name for node in job.graph.node_defs}
    assert op_names == {
        "scrape_telegram_data",
        "load_raw_to_postgres",
        "run_yolo_enrichment",
        "run_dbt_transformations",
    }


def test_dbt_transformations_depends_on_both_load_steps():
    """run_dbt_transformations must not run until both raw tables are loaded."""
    job = defs.get_job_def("medical_warehouse_pipeline")
    deps = job.graph.dependency_structure.input_to_upstream_outputs_for_node(
        "run_dbt_transformations"
    )
    upstream_node_names = {
        output.node_name for outputs in deps.values() for output in outputs
    }
    assert upstream_node_names == {"load_raw_to_postgres", "run_yolo_enrichment"}


def test_load_and_yolo_both_depend_on_scrape():
    job = defs.get_job_def("medical_warehouse_pipeline")
    for downstream in ["load_raw_to_postgres", "run_yolo_enrichment"]:
        deps = job.graph.dependency_structure.input_to_upstream_outputs_for_node(downstream)
        upstream_node_names = {
            output.node_name for outputs in deps.values() for output in outputs
        }
        assert upstream_node_names == {"scrape_telegram_data"}


def test_daily_schedule_configured():
    schedule = defs.get_schedule_def("daily_pipeline_schedule")
    assert schedule.cron_schedule == "0 2 * * *"
    assert schedule.job_name == "medical_warehouse_pipeline"


def test_failure_sensor_configured():
    sensor = defs.get_sensor_def("pipeline_failure_alert")
    assert sensor.name == "pipeline_failure_alert"
