# Tahakom MLOps course v6.7
"""Version 2 hands-on steps: streaming landing, dataset versions, active learning, edge node, governance gate."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from conftest import ROOT, load_module

PY = sys.executable
REQ = yaml.safe_load((ROOT / "evidence/requirements.yaml").read_text())


def assert_complete(evidence_dir: Path, lab: str, name: str) -> None:
    """The record exists and carries every key evidence/requirements.yaml demands, non-empty."""
    data = json.loads((evidence_dir / lab / f"{name}.json").read_text())["data"]
    missing = [k for k in REQ[lab][name] if k not in data or data[k] in (None, "", [], {})]
    assert not missing, f"{lab}/{name} lacks {missing}"


def run(args, cwd, **kw):
    return subprocess.run([PY, *map(str, args)], cwd=cwd, text=True, capture_output=True, **kw)


def test_c02_stream_landing_survives_crash_without_loss_or_duplicates(tmp_path, evidence_dir):
    lab, root = ROOT / "labs/C02.1-reproducible-pipeline", tmp_path / "stream"
    common = ["--root", root, "--events", "600"]
    assert run(["streaming/ingest.py", "produce", *common], lab).returncode == 0
    crash = run(["streaming/ingest.py", "consume", *common, "--crash-after", "2"], lab)
    assert crash.returncode == 17 and "before commit" in crash.stdout
    assert run(["streaming/ingest.py", "consume", *common], lab).returncode == 0
    v = run(["streaming/ingest.py", "verify", *common, "--record"], lab)
    assert v.returncode == 0, v.stdout + v.stderr
    assert_complete(evidence_dir, "C02.1", "stream_ingest")
    res = json.loads(v.stdout[: v.stdout.rindex("}") + 1])
    assert res["lost"] == 0 and res["duplicates_written"] == 0 and res["dlq_matches_invalid"]
    assert res["events_redelivered"] == 200 and res["resumed_from_offset"] == 200


def test_c02_commit_before_write_loses_events(tmp_path):
    lab, root = ROOT / "labs/C02.1-reproducible-pipeline", tmp_path / "bad"
    common = ["--root", root, "--events", "600"]
    run(["streaming/ingest.py", "produce", *common], lab)
    run(["streaming/ingest.py", "consume", *common, "--commit-before-write", "--crash-after", "2"], lab)
    run(["streaming/ingest.py", "consume", *common, "--commit-before-write"], lab)
    v = run(["streaming/ingest.py", "verify", *common], lab)
    assert v.returncode == 1 and '"lost": 0' not in v.stdout


def test_c02_validate_rejects_without_copying_content():
    mod = load_module(ROOT / "labs/C02.1-reproducible-pipeline/streaming/ingest.py", "ingest")
    good = {"message_id": "m1", "text": "hi", "lang": "ar", "channel": "app", "event_time": "2026-04-07T10:00:00+00:00"}
    assert mod.validate(good) is None
    assert mod.validate({**good, "event_time": "2026-04-07T10:00:00"}) == "event_time_without_timezone"
    assert mod.validate({**good, "channel": "fax"}) == "channel_out_of_domain"


@pytest.mark.skipif(shutil.which("dvc") is None and not (Path(sys.executable).parent / "dvc").exists(),
                    reason="dvc not installed")
def test_c02_dataset_version_restores_v1(tmp_path, evidence_dir):
    env_bin = str(Path(sys.executable).parent)
    w = tmp_path / "c022"
    (w / "published" / "date=2026-04-01").mkdir(parents=True)
    (w / "published" / "_manifest.json").write_text(json.dumps({"partitions": {"2026-04-01": {}}}))
    (w / "published" / "date=2026-04-01" / "p.txt").write_text("v1")
    sh = f"""set -e; export PATH={env_bin}:$PATH; cd {w}
git init -q && git config user.email t@t && git config user.name t
dvc init -q && dvc remote add -d local ../remote
dvc add -q published && git add published.dvc .gitignore .dvc/config && git commit -qm v1 && git tag v1 && dvc push -q
echo v2 > published/date=2026-04-01/p.txt
dvc add -q published && git commit -qam v2 && git tag v2 && dvc push -q
git checkout -q v1 -- published.dvc && dvc checkout -q published"""
    r = subprocess.run(["bash", "-c", sh], text=True, capture_output=True)
    assert r.returncode == 0, r.stderr
    assert (w / "published/date=2026-04-01/p.txt").read_text() == "v1"
    mod = load_module(ROOT / "labs/C02.2-data-quarantine/gate/dataset_version.py", "dataset_version")
    import os
    os.environ["PATH"] = env_bin + os.pathsep + os.environ["PATH"]
    assert mod.main(["--root", str(w), "--record"]) == 0
    assert_complete(evidence_dir, "C02.2", "dataset_version")


FEAST_PY = ROOT / ".venv-feast/bin/python"


@pytest.mark.skipif(not FEAST_PY.exists(), reason="Feast environment not built (make venv-feast)")
def test_c02_feature_parity_record_is_complete(evidence_dir):
    for args in (["capstone/features/make_customer_features.py"],
                 ["capstone/features/parity_test.py", "--record", "--entities", "40"]):
        r = subprocess.run([str(FEAST_PY), *args], cwd=ROOT, text=True, capture_output=True)
        assert r.returncode == 0, r.stdout + r.stderr
    assert_complete(evidence_dir, "C02.1", "feature_parity")


@pytest.mark.slow
def test_c03_active_learning_round_finds_more_errors_than_random(onnx_model, evidence_dir):
    r = run(["active/al_round.py", "--budget", "200", "--seeds", "0", "--model", onnx_model, "--record"],
            ROOT / "labs/C03.2-candidate-evaluation")
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout[r.stdout.index("{"):])
    assert out["picks"]["active"]["model_errors_found"] > 2 * out["picks"]["random"]["model_errors_found"]
    assert_complete(evidence_dir, "C03.2", "active_learning")


def test_c08_edge_node_store_and_forward_and_verified_updates(tmp_path, onnx_model, monkeypatch, evidence_dir):
    from fastapi.testclient import TestClient

    monkeypatch.setenv("RESULTS_DB", str(tmp_path / "results.db"))
    sys.path.insert(0, str(ROOT / "labs/C08.1-tiers-and-caching"))
    results = load_module(ROOT / "labs/C08.1-tiers-and-caching/tiers/results.py", "tiers_results_edge")
    results.DB = str(tmp_path / "results.db")
    client = TestClient(results.app)
    edge = load_module(ROOT / "labs/C08.1-tiers-and-caching/edge/edge_node.py", "edge_node")
    ch, st = tmp_path / "channel", tmp_path / "state"

    def args(**kw):
        base = dict(state=str(st), channel=str(ch), results="", requests=60, outage="10:40", update_at=-1,
                    spool_max=1000, prefix="t1", record=False)
        return type("A", (), {**base, **kw})

    edge.publish(ch, onnx_model, 1)
    r = edge.run(args(update_at=20), client=client)
    assert r["delivery_complete"] and r["spool"]["max_depth"] >= 30 and r["spool"]["left_after_drain"] == 0
    assert [u["status"] for u in r["updates"]] == ["installed", "deferred"]
    edge.publish(ch, onnx_model, 2, tamper=True)
    r = edge.run(args(requests=5, outage="", update_at=1, prefix="t2"), client=client)
    assert r["updates"][-1]["status"] == "rejected" and r["versions_served"] == {"1": 5}
    edge.publish(ch, onnx_model, 3)
    r = edge.run(args(requests=5, outage="", update_at=0, prefix="t3"), client=client)
    assert r["updates"][-1]["status"] == "installed" and r["versions_served"] == {"3": 5}
    r = edge.run(args(requests=50, outage="0:40", spool_max=10, prefix="t4", record=True), client=client)
    assert r["lost_to_overflow"] == 30 and not r["delivery_complete"] and r["delivered_everything_kept"]
    assert_complete(evidence_dir, "C08.1", "edge_node")


def test_c10_governance_gate_blocks_on_retention_drift(tmp_path, evidence_dir):
    lab = ROOT / "labs/C10.1-canary-rollback"
    card = tmp_path / "model_card.md"
    import pandas as pd
    import shutil
    # Test the full gate in an isolated copy with all four milestone sources.
    root = tmp_path / "code"
    for folder in ("labs/X3-pdpl-compliance", "labs/C10.1-canary-rollback", "capstone", "platform", "data/fixtures", "src"):
        shutil.copytree(ROOT/folder, root/folder)
    lab = root / "labs/C10.1-canary-rollback"
    for dest, key in [("features/feature_repo/data/customer_daily.parquet","customer_id"),
                      ("results/label_queue.parquet","message_id")]:
        path = root / "capstone" / dest
        path.parent.mkdir(parents=True, exist_ok=True)
        pd.DataFrame({key:["C0042"]}).to_parquet(path)
    card.write_text("".join(f"## {section}\nDocumented for the fixture.\n" for section in
                     ("Intended use","Out of scope","Evaluation","Limitations","Training data","Ethical and privacy considerations")))
    env = {**os.environ, "COURSE_IMAGE": "registry.local/mlops-labs@sha256:" + "a" * 64}
    logs = [tmp_path / name for name in ("gateway.log", "model.log")]
    for log in logs:
        log.write_text("status=200 latency_ms=20\\n")
    ok = run(["tools/governance_gate.py", "--model-card", card, "--approver", "lab-reviewer", "--logs", *logs, "--record"], lab, env=env)
    assert ok.returncode == 0, ok.stdout + ok.stderr
    no_digest = run(["tools/governance_gate.py", "--model-card", card], lab, env={k: v for k, v in env.items() if k != "COURSE_IMAGE"})
    assert no_digest.returncode == 1 and "tuple" in no_digest.stdout and "not a digest" in no_digest.stdout
    gate = json.loads((evidence_dir / "C10.1/governance_gate.json").read_text())["data"]
    assert_complete(evidence_dir, "C10.1", "governance_gate")
    assert gate["decision"] == "PROMOTE" and gate["checks"]["dsr"]["detail"]["stores_searched"] >= 2   # train + test; more once built
    card.write_text("# Model card\nTODO limitations\n")
    blocked = run(["tools/governance_gate.py", "--model-card", card], lab, env=env)
    assert blocked.returncode == 1 and "BLOCK" in blocked.stdout and "model owner" in blocked.stdout


def test_capstone_rag_gate_is_per_language(tmp_path, monkeypatch, evidence_dir):
    sys.path.insert(0, str(ROOT / "capstone"))
    ev = load_module(ROOT / "capstone/eval/rag_eval.py", "rag_eval_v2")
    monkeypatch.setenv("BM25_ANALYZER", "light")
    assert ev.main(["--retrieval-only", "--out", str(tmp_path / "light.json"), "--record"]) == 0
    assert_complete(evidence_dir, "capstone", "rag_eval")
    light = json.loads((tmp_path / "light.json").read_text())["summary"]
    assert light["n_ar"] == 39 and light["hit@3_en"] == 1.0 and light["hit@3_ar"] >= 0.85
    unc = light["uncertainty_by_policy"]["hit@3_ar"]
    assert unc["policies"] == 13 and unc["items"] == 39 and unc["effective_n"] < 39      # correlated phrasings
    lo, hi = unc["ci95_policy_bootstrap"]
    assert lo < 0.85 <= light["hit@3_ar"] <= hi
    assert light["gate"]["checks"]["hit@3_ar"]["confidence"] == "passes, not proven"
    monkeypatch.setenv("BM25_ANALYZER", "plain")
    assert ev.main(["--retrieval-only", "--out", str(tmp_path / "plain.json"),
                    "--previous", str(tmp_path / "light.json")]) == 1
    plain = json.loads((tmp_path / "plain.json").read_text())["summary"]
    assert not plain["gate"]["checks"]["hit@3_ar"]["pass"] and not plain["gate"]["checks"]["no_item_regression"]["pass"]


def test_fact_checks_accept_arabic_indic_digits_and_reject_wrong_values():
    from mlopslab.policy import fact_present

    assert fact_present("card_replacement_fee", "ar", "تكلفة البطاقة ٢٥ ريالا")
    assert not fact_present("card_replacement_fee", "en", "A replacement card is free.")
    assert fact_present("plan_upgrade", "ar", "يتغير السعر من دورة الفوترة التالية")


def test_soak_summary_counts_slow_requests_against_the_budget(evidence_dir):
    soak = load_module(ROOT / "capstone/tools/soak_report.py", "soak_report")
    fast = [(i / 50, 200, 20.0) for i in range(30 * 60 * 50)]
    ok = soak.summarize(fast, 30, "pod deleted")
    assert ok["performance_passed"] and not ok["passed"]
    from mlopslab.evidence import record

    record("capstone", "soak", ok)
    assert_complete(evidence_dir, "capstone", "soak")
    slow = fast[:-200] + [(29 * 60.0, 200, 900.0)] * 200          # one bad minute
    res = soak.summarize(slow, 30, "pod deleted")
    assert res["worst_minute_p95_ms"] == 900.0 and not res["performance_passed"]
    assert not soak.summarize(fast[:1500], 0.5, "none")["performance_passed"]   # too short to count


def test_c05_compare_refuses_different_conditions():
    cmp_mod = load_module(ROOT / "labs/C05.1-serving-platforms/compare.py", "compare_c05")
    base = {"target": "triton", "protocol": {"sha256": "a", "quick": False}, "model_digest": "sha256:x",
            "conditions": {"cpus": "2", "replicas": 2, "network_path": "localhost"}}
    ok, _ = cmp_mod.comparability([base, {**base, "target": "ray"}])
    assert ok
    ok, why = cmp_mod.comparability([base, {**base, "target": "kserve",
                                            "conditions": {**base["conditions"], "network_path": "port-forward"}}])
    assert not ok and any("port-forward" in w for w in why)
    ok, why = cmp_mod.comparability([base, {**base, "model_digest": "sha256:y"}])
    assert not ok and any("model digest" in w for w in why)


def test_c01_stall_budget_saves_14_bytes_but_memory_holds_16():
    sb = load_module(ROOT / "labs/C01.2-gpu-platform-evidence/tools/stall_budget.py", "stall_budget")
    assert sb.BYTES_PER_PARAM["adam-mixed"] == 14 and sb.IN_MEMORY_BYTES_PER_PARAM["adam-mixed"] == 16
    r = sb.budget(70e9, 20_000, 30, overhead_mb=0)
    assert abs(r["checkpoint_bytes"] / 1e12 - 0.98) < 1e-9 and abs(r["stall_s"] - 49) < 0.01


def test_grouped_rate_treats_policies_not_items_as_independent():
    from mlopslab.metrics import grouped_rate

    # 13 policies x 3 phrasings; two policies fail all three: strongly clustered
    clustered = {f"p{i}": [i >= 2] * 3 for i in range(13)}
    g = grouped_rate(clustered)
    assert g["value"] == round(33 / 39, 3) and g["design_effect"] > 2 and g["effective_n"] < 39 / 2
    assert g["groups_all_failed"] == ["p0", "p1"]
    # the same 6 misses spread one per policy: no clustering, narrower interval
    spread = {f"p{i}": [i >= 6, True, True] for i in range(13)}
    s = grouped_rate(spread)
    assert s["value"] == g["value"] and s["design_effect"] <= 1.0 and s["effective_n"] == 39
    assert (s["ci95_group_bootstrap"][1] - s["ci95_group_bootstrap"][0]) < \
        (g["ci95_group_bootstrap"][1] - g["ci95_group_bootstrap"][0])


def test_every_rubric_record_has_an_evidence_requirement():
    rubric = yaml.safe_load((ROOT / "capstone/rubric.yaml").read_text())["areas"]
    items = [alt for area in rubric.values() for e in area["evidence"] for alt in e.split("|")]   # "A|B": either record
    missing = [e for e in items if e.split("/")[1] not in (REQ.get(e.split("/")[0]) or {})]
    assert not missing
