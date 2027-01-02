# Tahakom MLOps course v6.7
"""Airflow 3 version of the same four steps (TaskFlow API, airflow.sdk).

Mount this file and ../../pipeline/steps.py into the dags folder (see
docker-compose.yaml next to it). Tasks run in-process in the Airflow worker,
which is built from orchestrators/airflow/Dockerfile with the course deps.

Trigger with a controlled failure:
    airflow dags trigger c021_intent_pipeline --conf '{"fail_once": "transform"}'
"""
from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta

from airflow.sdk import Param, dag, task

sys.path.insert(0, os.path.dirname(__file__))

WORK = os.environ.get("C021_WORK", "/opt/airflow/work")
RAW = os.environ.get("C021_RAW", "/opt/airflow/data/fixtures/train.parquet")


def _arm(fail_once: str) -> None:
    os.environ["FAIL_ONCE"] = fail_once or ""


@dag(
    dag_id="c021_intent_pipeline",
    schedule="@daily",
    start_date=datetime(2026, 1, 1),
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 2, "retry_delay": timedelta(seconds=20), "retry_exponential_backoff": True},
    params={"raw": Param(RAW, type="string"), "epochs": Param(3, type="integer", minimum=1),
            "fail_once": Param("", type="string", enum=["", "validate", "transform", "train", "evaluate"])},
    tags=["mlops", "C02.1"],
)
def c021_intent_pipeline():
    @task
    def validate(raw: str, fail_once: str) -> dict:
        import steps

        _arm(fail_once)
        r = steps.validate(raw, WORK)
        return {"path": r.outputs["validated"], "digest": r.digests["validated"], "cached": r.cached}

    @task
    def transform(v: dict, fail_once: str) -> dict:
        import steps

        _arm(fail_once)
        r = steps.transform(v["path"], WORK)
        return {"path": r.outputs["features"], "digest": r.digests["features"], "cached": r.cached}

    @task
    def train(t: dict, epochs: int, fail_once: str) -> dict:
        import steps

        _arm(fail_once)
        r = steps.train(t["path"], WORK, epochs=int(epochs))
        return {"path": r.outputs["model"], "digest": r.digests["model"], "cached": r.cached}

    @task
    def evaluate(t: dict, m: dict, fail_once: str) -> dict:
        import steps

        _arm(fail_once)
        r = steps.evaluate(t["path"], m["path"], WORK)
        return {"metrics": r.metrics, "digest": r.digests["metrics"]}

    fo = "{{ params.fail_once }}"
    v = validate("{{ params.raw }}", fo)
    t = transform(v, fo)
    m = train(t, "{{ params.epochs }}", fo)
    evaluate(t, m, fo)


c021_intent_pipeline()
