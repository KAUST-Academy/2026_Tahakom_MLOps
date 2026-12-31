# Tahakom MLOps course v6.4
"""Shared fixtures: deterministic data, a tiny trained ONNX model, isolated evidence dir."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(1, str(ROOT))          # capstone package
os.environ.setdefault("MLFLOW_DISABLE_TELEMETRY", "true")


@pytest.fixture(scope="session", autouse=True)
def fixtures_ready():
    from mlopslab.data import write_standard_fixtures

    if not (ROOT / "data/fixtures/test.parquet").exists():
        write_standard_fixtures(ROOT / "data/fixtures")


@pytest.fixture(autouse=True)
def evidence_dir(tmp_path, monkeypatch):
    import mlopslab.evidence as ev

    d = tmp_path / "evidence"
    monkeypatch.setattr(ev, "EVIDENCE_DIR", d)
    monkeypatch.setenv("MLOPS_EVIDENCE_DIR", str(d))
    return d


@pytest.fixture(scope="session")
def onnx_model(tmp_path_factory) -> Path:
    """Train the tiny model for one epoch and export it (about 10 s on a laptop)."""
    sys.path.insert(0, str(ROOT / "labs/C03.1-training-hpo-recovery/train"))
    from core import train_tiny

    from mlopslab.data import load_split
    from mlopslab.model import export_onnx

    model, _ = train_tiny({}, load_split("train", ROOT / "data/fixtures"), load_split("val", ROOT / "data/fixtures"),
                          epochs=2, seed=0)
    out = tmp_path_factory.mktemp("model") / "model.onnx"
    export_onnx(model, str(out))
    return out


def load_module(path: Path, name: str):
    import importlib.util

    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod
