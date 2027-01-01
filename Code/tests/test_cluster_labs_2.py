# Tahakom MLOps course v6.6
"""Regression tests for the cluster-lab fixes (C09.2 timeline, C10.1 gate, X1 bundle)."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(rel: str, name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_mttd_uses_the_earlier_of_alert_and_declare(tmp_path, monkeypatch):
    tl = load("labs/C09.2-incident-response/incident/timeline.py", "timeline_c092")
    monkeypatch.setattr(tl, "LOG", tmp_path / "i.jsonl")
    t0 = 1_000_000.0
    for kind, dt in (("inject", 0), ("declare", 200), ("alert", 700), ("mitigate", 900)):
        tl.LOG.open("a").write(__import__("json").dumps({"ts": t0 + dt, "kind": kind, "scenario": "S3"}) + "\n")
    s = tl.summary()
    assert s["detected_by"] == "human" and s["mttd_min"] == 3.3
    tl.LOG.write_text("")
    for kind, dt in (("inject", 0), ("alert", 300), ("declare", 600)):
        tl.LOG.open("a").write(__import__("json").dumps({"ts": t0 + dt, "kind": kind}) + "\n")
    assert tl.summary()["detected_by"] == "alert"


def test_bundle_never_ships_secrets_or_evidence(tmp_path, monkeypatch):
    b = load("platform/airgap/bundle.py", "bundle_x1")
    (tmp_path / "labs/C04.2/supply-chain").mkdir(parents=True)
    (tmp_path / "evidence/X1").mkdir(parents=True)
    for rel in ("labs/C04.2/supply-chain/cosign.key", "evidence/X1/bundle_load.json", "mlflow.db", "a.tar", "labs/x.py"):
        (tmp_path / rel).write_text("x")
    monkeypatch.setattr(b, "ROOT", tmp_path)                 # not a git checkout: the deny-list applies
    assert [str(p.relative_to(tmp_path)) for p in b.repo_files()] == ["labs/x.py"]


def test_bundle_tarball_in_a_git_checkout_holds_tracked_files_only(tmp_path, monkeypatch):
    import subprocess

    b = load("platform/airgap/bundle.py", "bundle_x1b")
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / "tracked.py").write_text("x")
    (tmp_path / "cosign.key").write_text("secret")
    subprocess.run(["git", "-C", str(tmp_path), "add", "tracked.py"], check=True)
    monkeypatch.setattr(b, "ROOT", tmp_path)
    assert [p.name for p in b.repo_files()] == ["tracked.py"]


def test_wheels_are_downloaded_for_the_enclave_not_this_machine():
    b = load("platform/airgap/bundle.py", "bundle_x1c")

    class A:
        wheels_for_this_machine = False
        wheel_platform = ["manylinux_2_28_x86_64"]
        wheel_python = "3.12"

    args = b.wheel_args(A())
    assert "--only-binary=:all:" in args and args[args.index("--python-version") + 1] == "3.12"
    A.wheels_for_this_machine = True
    assert b.wheel_args(A()) == []
