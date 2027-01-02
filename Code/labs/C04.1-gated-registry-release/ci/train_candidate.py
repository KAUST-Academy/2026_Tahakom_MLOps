#!/usr/bin/env python3
# Tahakom MLOps course v6.7
"""CI job 2: train the candidate from versioned fixtures and log it to MLflow.

    python ci/train_candidate.py --params ci/params.yaml --out build/candidate
Writes build/candidate/{model.onnx, model.pt, meta.json}. meta.json carries
the MLflow run id and model id that the register job will use.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import torch
import yaml

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "labs/C03.1-training-hpo-recovery/train"))
from core import DEFAULTS, train_tiny  # noqa: E402

from mlopslab.data import frame_digest, load_split  # noqa: E402
from mlopslab.model import export_onnx  # noqa: E402
from mlopslab.tracking import setup_mlflow  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--params", default=str(Path(__file__).with_name("params.yaml")))
    ap.add_argument("--out", default="build/candidate")
    a = ap.parse_args()
    cfg = yaml.safe_load(Path(a.params).read_text())
    fx = ROOT / "data" / "fixtures"
    train_df, val_df = load_split("train", fx), load_split("val", fx)
    torch.set_num_threads(2)
    model, res = train_tiny(cfg["model"], train_df, val_df, epochs=cfg["epochs"], seed=cfg["seed"])
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    torch.save(model.state_dict(), out / "model.pt")
    export_onnx(model, str(out / "model.onnx"))

    mlflow = setup_mlflow(os.environ.get("MLFLOW_EXPERIMENT", "c04-ci"))
    tags = {"git.sha": os.environ.get("GITHUB_SHA", "local"), "git.ref": os.environ.get("GITHUB_REF", "local"),
            "ci.run_url": (f"{os.environ.get('GITHUB_SERVER_URL', '')}/{os.environ.get('GITHUB_REPOSITORY', '')}"
                           f"/actions/runs/{os.environ['GITHUB_RUN_ID']}") if os.environ.get("GITHUB_RUN_ID") else "local",
            "data.train_digest": frame_digest(train_df), "data.val_digest": frame_digest(val_df),
            "image": os.environ.get("COURSE_IMAGE", "runner")}
    with mlflow.start_run(run_name=f"ci-{tags['git.sha'][:8]}", tags=tags) as run:
        mlflow.log_params({**DEFAULTS, **cfg["model"], "epochs": cfg["epochs"], "seed": cfg["seed"]})
        mlflow.log_metric("val_macro_f1", res["val_macro_f1"])
        info = mlflow.pytorch.log_model(model, name="model", serialization_format="pickle")
        mlflow.log_artifact(str(out / "model.onnx"), artifact_path="onnx")
    meta = {"run_id": run.info.run_id, "model_id": info.model_id, "val_macro_f1": res["val_macro_f1"], **tags}
    (out / "meta.json").write_text(json.dumps(meta, indent=2))
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
