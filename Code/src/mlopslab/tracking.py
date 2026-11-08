"""MLflow setup shared by every lab.

Default (laptop / CPU route): SQLite metadata at <repo>/mlflow.db and artifacts
under <repo>/mlartifacts. In the cluster set MLFLOW_TRACKING_URI to the course
server (http://mlflow.mlops.svc:5000); nothing else changes.
"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")
os.environ.setdefault("MLFLOW_DISABLE_TELEMETRY", "true")   # no outbound calls from classroom/air-gapped nodes
os.environ.setdefault("DO_NOT_TRACK", "true")


def tracking_uri() -> str:
    return os.environ.get("MLFLOW_TRACKING_URI", f"sqlite:///{ROOT}/mlflow.db")


def setup_mlflow(experiment: str):
    import mlflow

    mlflow.set_tracking_uri(tracking_uri())
    if mlflow.get_experiment_by_name(experiment) is None:
        artifact_location = None
        if tracking_uri().startswith("sqlite"):
            artifact_location = (ROOT / "mlartifacts" / experiment).as_uri()
        mlflow.create_experiment(experiment, artifact_location=artifact_location)
    mlflow.set_experiment(experiment)
    return mlflow
