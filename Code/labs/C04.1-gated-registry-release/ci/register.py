#!/usr/bin/env python3
# Tahakom MLOps course v6.4
"""CI job 3 (behind the protected `model-registry` environment): register and alias.

    python ci/register.py --candidate build/candidate --eval build/eval.json --initiated-by "$GITHUB_ACTOR"
    (offline/act: add --manual-approval --approved-by "$APPROVER")

Registers from the model id (keeps MLflow 3 LoggedModel lineage), sets the
`challenger` alias and records provenance as version tags. It never touches
`champion`: promotion is a separate, approved release (C10.1).
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from mlopslab.data import file_digest
from mlopslab.evidence import record
from mlopslab.tracking import setup_mlflow

MODEL_NAME = os.environ.get("REGISTERED_MODEL", "icop-intent")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--candidate", default="build/candidate")
    ap.add_argument("--eval", default="build/eval.json")
    ap.add_argument("--initiated-by", default=os.environ.get("GITHUB_ACTOR", "local"))
    ap.add_argument("--approved-by", help="Explicit manual reviewer, if recorded")
    ap.add_argument("--manual-approval", action="store_true",
                    help="offline route (act): no GitHub environment gate existed; record the approval as manual")
    a = ap.parse_args()
    review_url = ""
    if not a.manual_approval and os.getenv("GITHUB_RUN_ID") and os.getenv("GITHUB_REPOSITORY"):
        host = os.getenv("GITHUB_SERVER_URL", "https://github.com")
        review_url = f"{host}/{os.environ['GITHUB_REPOSITORY']}/actions/runs/{os.environ['GITHUB_RUN_ID']}"
    meta = json.loads((Path(a.candidate) / "meta.json").read_text())
    ev = json.loads(Path(a.eval).read_text())
    mlflow = setup_mlflow(os.environ.get("MLFLOW_EXPERIMENT", "c04-ci"))
    client = mlflow.MlflowClient()
    mv = mlflow.register_model(f"models:/{meta['model_id']}", MODEL_NAME)
    tags = {"git.sha": meta.get("git.sha", "local"), "ci.run_url": meta.get("ci.run_url", ""),
            "eval.digest": file_digest(a.eval), "eval.macro_f1": str(ev["candidate"]["macro_f1"]),
            "eval.test_digest": ev["test_digest"], "initiated_by": a.initiated_by,
            "approval.run_url": review_url,
            "approval.mode": "manual-no-environment" if a.manual_approval else "github-environment",
            "onnx.digest": ev["candidate"]["model_digest"], "gate": "passed"}
    if a.approved_by and a.manual_approval:
        tags["approved_by"] = a.approved_by
    for k, v in tags.items():
        client.set_model_version_tag(MODEL_NAME, mv.version, k, v)
    client.set_registered_model_alias(MODEL_NAME, "challenger", mv.version)
    print(f"registered {MODEL_NAME} v{mv.version} as @challenger (run {meta['run_id']})")
    record("C04.1", "registration", {"model_name": MODEL_NAME, "version": mv.version, "alias": "challenger",
                                     "run_id": meta["run_id"], "model_id": meta["model_id"],
                                     "approval": {"approved_by": tags.get("approved_by"), "run_url": review_url,
                                                  "environment": None if a.manual_approval else "model-registry",
                                                  "mode": tags["approval.mode"]},
                                     "tags": tags})


if __name__ == "__main__":
    main()
