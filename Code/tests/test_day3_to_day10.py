# Tahakom MLOps course v6.5
import json
import sys

import numpy as np
import pytest

from conftest import ROOT, load_module


def test_c03_core_training_learns(tmp_path):
    sys.path.insert(0, str(ROOT / "labs/C03.1-training-hpo-recovery/train"))
    from core import train_tiny

    from mlopslab.data import load_split

    _, res = train_tiny({}, load_split("train").head(2000), load_split("val").head(600), epochs=2, seed=0)
    assert res["val_macro_f1"] > 0.6 and len(res["history"]) == 2


def test_c03_gate_rule_rejects_inferior_candidate(tmp_path):
    gate = load_module(ROOT / "labs/C03.2-candidate-evaluation/gate/apply_gate.py", "apply_gate")
    import yaml

    rule = yaml.safe_load((ROOT / "labs/C03.2-candidate-evaluation/gate/acceptance_rule.yaml").read_text())
    good = {"macro_f1": 0.9, "ci": [0.88, 0.92]}
    sl = {"lang=ar": {"macro_f1": 0.9}, "channel=call_transcript": {"macro_f1": 0.9}}
    cand = {"overall": good, "slices": sl, "calibration": {"ece_after": 0.02},
            "robustness": {"typo": {"flip_rate": 0.05}, "courtesy_prefix": {"flip_rate": 0.01},
                           "arabic_diacritics": {"flip_rate": 0.0}}}
    rep = {"candidates": {"baseline": cand, "candidate": cand}, "paired_delta_macro_f1": {"ci": [-0.02, 0.01]}}
    assert not all(x["pass"] for x in gate.check(rep, rule))         # CI low -0.02 < -0.005
    rep["paired_delta_macro_f1"]["ci"] = [-0.003, 0.01]
    assert all(x["pass"] for x in gate.check(rep, rule))


def test_c04_ci_gate_exit_codes(tmp_path):
    ev = {"test_digest": "x", "candidate": {"macro_f1": 0.9, "ar_macro_f1": 0.88, "ci": [0.89, 0.91]},
          "champion": {"version": "3"}, "delta_vs_champion": {"delta": -0.001, "ci": [-0.004, 0.002]}}
    p = tmp_path / "eval.json"
    p.write_text(json.dumps(ev))
    gate = load_module(ROOT / "labs/C04.1-gated-registry-release/ci/gate.py", "ci_gate")
    sys.argv = ["gate", "--eval", str(p)]
    assert gate.main() == 0
    sys.argv = ["gate", "--eval", str(p), "--min-f1", "0.95"]
    assert gate.main() == 1


def test_c04_chart_schema_rejects_tags_and_aliases():
    import copy

    import jsonschema
    import yaml

    chart = ROOT / "labs/C04.2-gpu-infrastructure-delivery/charts/intent-serving"
    schema = json.loads((chart / "values.schema.json").read_text())
    values = yaml.safe_load((chart / "values.yaml").read_text())
    jsonschema.validate(values, schema)
    for path, bad in [(("image", "digest"), "latest"), (("model", "version"), "champion")]:
        v = copy.deepcopy(values)
        v[path[0]][path[1]] = bad
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate(v, schema)


def test_c07_placement_reference_answers():
    pl = load_module(ROOT / "labs/C07.1-llm-serving/plan/placement.py", "placement")
    rec = lambda m, h: pl.recommend(pl.MODELS[m], pl.HARDWARE[h], pl.options(pl.MODELS[m], pl.HARDWARE[h], 8192))  # noqa: E731
    assert rec("qwen3-32b", "h100x4")["layout"] == "TP1 x DP4" and rec("qwen3-32b", "h100x4")["precision"] == "fp8"
    r = rec("llama-3.1-70b", "a100-40x8")
    assert r["layout"] == "TP4 x DP2" and r["precision"] == "int8-w8a8"       # no FP8 math on A100
    assert "EP16" in rec("deepseek-v3", "h200x8x2")["layout"]
    assert rec("deepseek-v3", "h100x4") is None
    assert pl.kv_bytes_per_token(pl.MODELS["llama-3.1-70b"]) == 2 * 80 * 8 * 128 * 2


def test_c08_fallback_beats_freeze_in_outage():
    sim = load_module(ROOT / "labs/C08.2-autoscaling-recovery/sim/autoscale_sim.py", "autoscale_sim")
    _, freeze = sim.simulate("freeze")
    _, fallback = sim.simulate("fallback")
    assert fallback["slo_violation_seconds"] < freeze["slo_violation_seconds"]
    assert fallback["requests_dropped"] <= freeze["requests_dropped"]


def test_c09_burn_rate_predictions():
    pa = load_module(ROOT / "labs/C09.2-incident-response/incident/predict_alert.py", "predict_alert")
    series = [0.5] * 15 + [0.0] * 200
    thr = 14.4 * pa.SLO_BUDGET
    fire = next(t for t in range(200) if pa.window_ratio(series, t, 60) > thr and pa.window_ratio(series, t, 5) > thr)
    assert 7 <= fire <= 9
    short = [0.1] * 20 + [0.0] * 200
    assert not any(pa.window_ratio(short, t, 60) > thr for t in range(200))


def test_c09_drift_control_vs_shift(tmp_path, onnx_model):
    sys.argv = ["drift", "--current", "replay_baseline", "--model", str(onnx_model), "--out", str(tmp_path / "a.json")]
    dr = load_module(ROOT / "labs/C09.1-telemetry-drift-eval/drift/drift_report.py", "drift_report")
    dr.main()
    control = json.loads((tmp_path / "a.json").read_text())
    assert control["response"]["action"] == "none"
    sys.argv[2] = "replay_shifted"
    sys.argv[-1] = str(tmp_path / "b.json")
    dr.main()
    shifted = json.loads((tmp_path / "b.json").read_text())
    assert shifted["features"]["lang"]["status"] == "alert"


def test_c06_capacity_two_ceilings():
    cap = load_module(ROOT / "labs/C06.2-multicamera-capacity/tools/capacity.py", "capacity")
    sys.argv = ["capacity", "--runs", str(ROOT / "labs/C06.2-multicamera-capacity/fixtures/worksheet_inputs.json")]
    cap.main()


def test_c06_event_privacy_contract():
    import subprocess

    tool = ROOT / "labs/C06.2-multicamera-capacity/tools/check_events.py"
    r = subprocess.run([sys.executable, str(tool), "--events",
                        str(ROOT / "labs/C06.2-multicamera-capacity/fixtures/sample_events.jsonl")], capture_output=True, text=True)
    assert r.returncode == 1 and "thumbnail" in r.stdout


def test_capstone_corpus_and_retrieval():
    sys.path.insert(0, str(ROOT / "capstone"))
    from rag.retriever import BM25Index

    meta = json.loads((ROOT / "capstone/rag/CORPUS.json").read_text())
    assert meta["documents"] >= 50 and meta["approx_tokens"] > 25000
    idx = BM25Index()
    qa = [json.loads(x) for x in (ROOT / "capstone/eval/rag_qa.jsonl").read_text().splitlines()]
    assert len(qa) == 76 and sum(q["lang"] == "ar" for q in qa) == 39
    hits = [any(h["doc"].startswith(q["expected_doc_prefix"]) for h in idx.search(q["question"], 3)) for q in qa]
    assert np.mean(hits) >= 0.85


def test_capstone_consumer_routes_poison_to_dlq(onnx_model, monkeypatch):
    from fastapi.testclient import TestClient

    import mlopslab.serve as serve
    from capstone.services.stream import DLQ, PREDICTIONS, MemoryBus, process_batch

    monkeypatch.setitem(serve.cfg, "model_path", str(onnx_model))
    bus = MemoryBus()
    batch = [("m1", {"message_id": "m1", "text": "I lost my card"}), ("m2", {"message_id": "m2", "text": "x" * 900})]
    with TestClient(serve.app) as c:
        s = process_batch(bus, batch, "", c, {})
    assert s == {"scored": 1, "dlq": 1, "retried": 0}
    assert bus.topics[PREDICTIONS][0][1]["message_id"] == "m1" and bus.topics[DLQ][0][0] == "m2"


def test_evidence_check_reports_missing(evidence_dir):
    from mlopslab.evidence import check, record

    record("C01.2", "stall_budget", {"checkpoint_bytes": 1, "write_bw_mbps": 1, "stall_s": 1, "stall_pct": 1})
    problems = check("C01.2")
    assert any("utilization" in p for p in problems) and not any("stall_budget" in p for p in problems)


def test_active_learning_selection_respects_budget_and_diversity():
    sel = load_module(ROOT / "capstone/tools/select_for_labeling.py", "select_for_labeling")
    rng = np.random.default_rng(0)
    probs = rng.dirichlet(np.ones(12) * 0.3, size=500)
    idx, n_unc = sel.select(probs, budget=100, per_intent=5, random_share=0.2)
    assert len(idx) == 100 and len(set(idx.tolist())) == 100
    assert n_unc <= 80 and max(np.bincount(probs[idx[:n_unc]].argmax(1), minlength=12)) <= 5


def test_x1_internal_ref_keeps_repository_path():
    load = load_module(ROOT / "platform/airgap/load.py", "airgap_load")
    assert load.internal_ref("reg.internal:5000", "nvcr.io/nvidia/tritonserver:26.07-py3") == \
        "reg.internal:5000/nvidia/tritonserver"
    assert load.internal_ref("reg.internal:5000", "postgres:17.6") == "reg.internal:5000/postgres"
    assert load.internal_ref("r:1", "ghcr.io/org/app@sha256:" + "a" * 64) == "r:1/org/app"


def test_x2_arabic_variants_change_text_but_normalize_back():
    rob = load_module(ROOT / "labs/X2-arabic-llm/arabic_robustness.py", "arabic_robustness")
    from mlopslab.text import normalize

    q = "كم تكلفة البطاقة البديلة؟"
    for fn in (rob.diacritize, rob.tatweel, rob.orthography):
        assert fn(q) != q and normalize(fn(q)) == normalize(q)


def test_x3_pdpl_check_passes_on_course_config_and_fails_on_retention_drift(tmp_path, monkeypatch):
    import yaml

    chk = load_module(ROOT / "labs/X3-pdpl-compliance/pdpl_check.py", "pdpl_check")
    monkeypatch.setattr(sys, "argv", ["pdpl_check"])
    assert chk.main() == 0
    docs = list(yaml.safe_load_all((ROOT / "capstone/deploy/platform/kafka-topics.yaml").read_text()))
    docs[0]["spec"]["config"]["retention.ms"] = 30 * 86_400_000
    bad = tmp_path / "topics.yaml"
    bad.write_text(yaml.safe_dump_all(docs))
    monkeypatch.setattr(sys, "argv", ["pdpl_check", "--topics", str(bad)])
    assert chk.main() == 1
