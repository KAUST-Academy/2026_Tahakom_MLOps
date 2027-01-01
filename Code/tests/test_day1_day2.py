# Tahakom MLOps course v6.6
import json
import shutil

import pandas as pd
import pytest

from conftest import ROOT, load_module

C011 = ROOT / "labs/C01.1-gpu-container-isolation"
C012 = ROOT / "labs/C01.2-gpu-platform-evidence"
C021 = ROOT / "labs/C02.1-reproducible-pipeline"
C022 = ROOT / "labs/C02.2-data-quarantine"


@pytest.mark.parametrize("driver,cuda,verdict", [
    ("580.65.06", "13.0", "ok"), ("570.124.06", "13.0", "fail"), ("570.124.06", "12.9", "ok-minor-compat"),
    ("525.60.13", "12.8", "ok-minor-compat"), ("470.82.01", "12.0", "fail"), ("575.51.03", "12.9", "ok")])
def test_cuda_compat(driver, cuda, verdict):
    m = load_module(C011 / "tools/cuda_compat.py", "cuda_compat")
    assert m.check(driver, cuda)["verdict"] == verdict


class FakeKube:
    def __init__(self, status="True", validate_ok=True):
        self.cond = {"type": "GPUXidError", "status": status, "reason": "GPUXidFatal", "message": "Xid 79"}
        self.taints, self.cordoned, self.calls = set(), False, []

    def condition(self, node):
        return self.cond

    def set_condition(self, node, status, reason, message):
        self.cond = {"type": "GPUXidError", "status": status, "reason": reason, "message": message}

    def taint(self, node, reason):
        self.taints.add(reason)

    def untaint(self, node):
        self.taints.clear()

    def cordon(self, node):
        self.cordoned = True

    def uncordon(self, node):
        self.cordoned = False

    def drain(self, node, timeout="120s"):
        self.calls.append("drain")

    def restart_npd(self, node):
        self.calls.append("restart_npd")

    def annotate(self, node, k, v):
        self.calls.append("annotate")


def test_remediation_returns_node_only_after_validation():
    m = load_module(C012 / "tools/remediate.py", "remediate")
    k = FakeKube()
    res = m.remediate(k, "gpu-1", reboot_seconds=0)
    assert res["final_state"] == "in-service" and not k.cordoned and not k.taints
    assert [s["step"] for s in res["steps"]][:3] == ["detected", "quarantined", "drained"]
    k2 = FakeKube()
    res2 = m.remediate(k2, "gpu-1", reboot_seconds=0, validate=lambda n: False)
    assert res2["final_state"] == "quarantined" and "remediation-failed" in k2.taints


def test_healthy_node_is_left_alone():
    m = load_module(C012 / "tools/remediate.py", "remediate")
    assert m.remediate(FakeKube(status="False"), "gpu-1", reboot_seconds=0)["final_state"] == "no-action"


def test_stall_budget_arithmetic():
    m = load_module(C012 / "tools/stall_budget.py", "stall_budget")
    b = m.budget(7e9, write_mbps=1000, interval_min=30)
    assert b["checkpoint_bytes"] == int(7e9 * 14 + 50e6)
    assert abs(b["stall_s"] - 98.05) < 0.01 and b["async_stall_s"] < b["stall_s"]


def test_pipeline_retry_cache_and_repeatability(tmp_path, monkeypatch):
    run_local = load_module(C021 / "pipeline/run_local.py", "run_local")
    raw = tmp_path / "raw.parquet"
    pd.read_parquet(ROOT / "data/fixtures/val.parquet").to_parquet(raw, index=False)
    monkeypatch.setenv("FAIL_ONCE", "transform")
    m1 = run_local.run(str(raw), str(tmp_path / "w1"), epochs=1)
    failed = [a for a in m1["attempts"] if a["status"] == "failed"]
    assert failed and failed[0]["step"] == "transform"
    monkeypatch.delenv("FAIL_ONCE")
    m2 = run_local.run(str(raw), str(tmp_path / "w1"), epochs=1)
    assert all(a.get("cached") for a in m2["attempts"])
    m3 = run_local.run(str(raw), str(tmp_path / "w2"), epochs=1)
    assert m3["output_digests"] == m1["output_digests"]


def test_quarantine_gate_end_to_end(tmp_path):
    ml = load_module(C022 / "gate/make_landing.py", "make_landing")
    import sys

    sys.path.insert(0, str(C022 / "gate"))
    rg = load_module(C022 / "gate/run_gate.py", "run_gate")
    rp = load_module(C022 / "gate/repair.py", "repair")
    root = tmp_path / "c022"
    sys.argv = ["make_landing", "--root", str(root)]
    ml.main()
    actions = {d: rg.gate_one(root, d)["action"] for d in
               ["2026-04-01", "2026-04-02", "2026-04-03", "2026-04-04", "2026-04-05", "2026-04-06"]}
    assert [d for d, a in actions.items() if a == "quarantined"] == ["2026-04-02", "2026-04-04", "2026-04-05"]
    sys.argv = ["repair", "--root", str(root), "--partition", "2026-04-02", "--fix", "rename:message=text", "--by", "t"]
    rp.main()
    assert rg.gate_one(root, "2026-04-02")["action"] == "published"
    assert rg.gate_one(root, "2026-04-01")["action"].startswith("no-op")
    manifest = json.loads((root / "published/_manifest.json").read_text())
    assert "2026-04-05" not in manifest["partitions"]
    # audit trail survives a successful repair; manifest paths are relative to --root
    rec = json.loads((root / "quarantine/date=2026-04-02/record.json").read_text())
    assert rec["status"] == "published-after-repair" and rec["repairs"]
    assert manifest["partitions"]["2026-04-02"]["path"] == "published/date=2026-04-02/part-000.parquet"
    # a reject decision survives a rerun
    sys.argv = ["repair", "--root", str(root), "--partition", "2026-04-05", "--fix", "reject", "--by", "t"]
    rp.main()
    assert rg.gate_one(root, "2026-04-05")["action"].startswith("no-op")
    rec5 = json.loads((root / "quarantine/date=2026-04-05/record.json").read_text())
    assert rec5["status"] == "rejected-request-upstream-resend"
    # make_landing refuses to wipe a root that holds a repo
    (root / ".dvc").mkdir()
    sys.argv = ["make_landing", "--root", str(root)]
    with pytest.raises(SystemExit):
        ml.main()
    shutil.rmtree(root)
