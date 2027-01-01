# Tahakom MLOps course v6.6
"""Fetch a registered model's ONNX artifact and verify it before serving.

    python -m mlopslab.fetch_model --name icop-intent --version 3 --out /models/model.onnx

Used as the init container of the serving chart. It refuses to start the
server if the artifact digest differs from the digest recorded on the registry
version at registration time (tag onnx.digest): what was evaluated is what runs.
Mutable aliases (champion/challenger) are rejected; deployments name versions.
"""
from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
from pathlib import Path

from .data import file_digest
from .tracking import setup_mlflow


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", default="icop-intent")
    ap.add_argument("--version", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    if not a.version.isdigit():
        print(f"refusing mutable reference '{a.version}': deploy an immutable version number", file=sys.stderr)
        return 2
    mlflow = setup_mlflow("serving")
    mv = mlflow.MlflowClient().get_model_version(a.name, a.version)
    d = tempfile.mkdtemp()
    path = Path(mlflow.artifacts.download_artifacts(run_id=mv.run_id, artifact_path="onnx", dst_path=d))
    onnx = next(path.glob("*.onnx"))
    digest = file_digest(onnx)
    expected = mv.tags.get("onnx.digest")
    if expected and expected != digest:
        print(f"DIGEST MISMATCH for {a.name} v{a.version}: registry says {expected}, artifact is {digest}",
              file=sys.stderr)
        return 3
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(onnx, a.out)
    print(f"{a.name} v{a.version} -> {a.out} ({digest}, verified={bool(expected)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
