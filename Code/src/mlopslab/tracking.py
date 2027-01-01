# Tahakom MLOps course v6.5
"""MLflow setup shared by every lab.

Default (laptop / CPU route): SQLite metadata at <repo>/mlflow.db and artifacts
under <repo>/mlartifacts. In the cluster set MLFLOW_TRACKING_URI to the course
server (http://mlflow.mlops.svc:5000); nothing else changes.
"""
from __future__ import annotations

import os
import random
import time
from pathlib import Path

ROOT = Path(os.environ.get("MLOPS_LABS_ROOT", Path(__file__).resolve().parents[2]))   # as mlopslab.evidence
os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")
os.environ.setdefault("MLFLOW_DISABLE_TELEMETRY", "true")   # no outbound calls from classroom/air-gapped nodes
os.environ.setdefault("DO_NOT_TRACK", "true")


def tracking_uri() -> str:
    return os.environ.get("MLFLOW_TRACKING_URI", f"sqlite:///{ROOT}/mlflow.db")


def setup_mlflow(experiment: str):
    import mlflow
    from mlflow.exceptions import MlflowException

    mlflow.set_tracking_uri(tracking_uri())
    for attempt in range(5):   # parallel workers on a brand-new sqlite file race to create its tables: retry
        try:
            exists = mlflow.get_experiment_by_name(experiment) is not None
            break
        except Exception:
            if attempt == 4:
                raise
            time.sleep(0.5 + random.random())
    if not exists:
        artifact_location = None
        if tracking_uri().startswith("sqlite"):
            artifact_location = (ROOT / "mlartifacts" / experiment).as_uri()
        try:
            mlflow.create_experiment(experiment, artifact_location=artifact_location)
        except MlflowException:
            # Parallel workers (C03.1 Step 2) race between the check and the create: the loser uses the winner's.
            if mlflow.get_experiment_by_name(experiment) is None:
                raise
    mlflow.set_experiment(experiment)
    return mlflow
