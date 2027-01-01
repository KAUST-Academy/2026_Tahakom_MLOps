#!/usr/bin/env python3
# Tahakom MLOps course v6.6
"""Register `icop-intent` versions 1..N in the cluster's MLflow, for the labs that deploy the serving chart.

    kubectl -n mlops port-forward svc/mlflow 5000:5000 &
    MLFLOW_TRACKING_URI=http://localhost:5000 python scripts/seed_cluster_model.py --versions 2

The chart's and the Rollout's `fetch-model` init container read `icop-intent` version N from the cluster
MLflow (not your laptop's) and check the `onnx.digest` tag. Use this when C04.1 registered the model on the
laptop only. The artifact is `artifacts/candidates/baseline/model.onnx` (C03.1 Step 4); if that is missing, a
tiny model is trained for two epochs on the fixtures. Every version carries the same file: the canary lab
changes behaviour through the Rollout's environment, not through the weights.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "labs" / "C03.1-training-hpo-recovery" / "train"))


def onnx_file(path: Path) -> Path:
    if path.exists():
        return path
    print(f"{path} not found: training a tiny model for 2 epochs (C03.1 Step 4 makes the real one)")
    from core import train_tiny

    from mlopslab.data import load_split
    from mlopslab.model import export_onnx

    fx = ROOT / "data" / "fixtures"
    model, _ = train_tiny({}, load_split("train", fx), load_split("val", fx), epochs=2, seed=0)
    path.parent.mkdir(parents=True, exist_ok=True)   # the same place C03.1 Step 4 writes: later steps read it
    export_onnx(model, str(path))
    return path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--versions", type=int, default=1, help="register versions 1..N")
    ap.add_argument("--name", default="icop-intent")
    ap.add_argument("--onnx", default=str(ROOT / "artifacts" / "candidates" / "baseline" / "model.onnx"))
    a = ap.parse_args()
    if not os.environ.get("MLFLOW_TRACKING_URI", "").startswith("http"):
        print("set MLFLOW_TRACKING_URI to the cluster MLflow (port-forward svc/mlflow 5000)", file=sys.stderr)
        return 2
    from mlopslab.data import file_digest
    from mlopslab.tracking import setup_mlflow

    model = onnx_file(Path(a.onnx))
    mlflow = setup_mlflow("cluster-seed")
    client = mlflow.MlflowClient()
    existing = []
    try:
        existing = [int(v.version) for v in client.search_model_versions(f"name='{a.name}'")]
    except Exception:
        pass
    for _ in range(max(0, a.versions - len(existing))):
        with mlflow.start_run(run_name="seed") as run:
            mlflow.log_artifact(str(model), artifact_path="onnx")
        try:
            client.create_registered_model(a.name)
        except Exception:
            pass   # already there
        mv = client.create_model_version(a.name, f"runs:/{run.info.run_id}/onnx", run.info.run_id,
                                         tags={"onnx.digest": file_digest(model), "seeded.by": "scripts/seed_cluster_model.py"})
        print(f"registered {a.name} v{mv.version}")
    final = sorted(int(v.version) for v in client.search_model_versions(f"name='{a.name}'"))
    print(f"{a.name}: versions {final}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
