#!/usr/bin/env python3
# Tahakom MLOps course v6.4
"""Record which orchestrator ran the pipeline and how it was triggered.

    python pipeline/record_orchestrator.py --engine kfp --artifact intent_pipeline.yaml \
        --trigger manual --run-id <kfp run id> --retry-observed transform
    python pipeline/record_orchestrator.py --engine airflow \
        --artifact orchestrators/airflow/intent_pipeline_dag.py --trigger schedule:@daily --run-id <dag run id>

Fill the comparison with what you observed, not what the docs claim.
"""
import argparse

from mlopslab.data import file_digest
from mlopslab.evidence import record


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", choices=["airflow", "kfp", "local"], required=True)
    ap.add_argument("--artifact", required=True, help="compiled pipeline YAML or DAG file")
    ap.add_argument("--trigger", required=True, help="manual | schedule:<cron> | asset:<name> | event:<source>")
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--retry-observed", default="")
    ap.add_argument("--config-lines", type=int, help="lines of orchestration code you wrote")
    ap.add_argument("--notes", default="")
    a = ap.parse_args()
    record("C02.1", "orchestrator", {
        "engine": a.engine,
        "artifact": {"path": a.artifact, "digest": file_digest(a.artifact)},
        "trigger": a.trigger,
        "run_id": a.run_id,
        "retry_observed_in": a.retry_observed,
        "config_lines": a.config_lines,
        "notes": a.notes,
    })


if __name__ == "__main__":
    main()
