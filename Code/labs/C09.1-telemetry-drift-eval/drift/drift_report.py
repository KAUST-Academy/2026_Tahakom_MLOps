#!/usr/bin/env python3
# Tahakom MLOps course v6.7
"""Compare a current window against the pinned reference: input drift, prediction drift, realized quality.

    python drift/drift_report.py --current replay_shifted --model ../../artifacts/candidates/baseline/model.onnx
    python drift/drift_report.py --current replay_baseline ...      # control: same population, no alert

Labels in the replay fixtures make realized quality computable here; in
production labels arrive late (agent accept/edit/reject events), so the report
states label coverage and the quality section is marked provisional until it is
high enough.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd
import yaml

from mlopslab import INTENTS
from mlopslab.data import frame_digest, load_split
from mlopslab.infer import OnnxIntentModel
from mlopslab.metrics import js_distance, macro_f1, psi, softmax
from mlopslab.text import tokens

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parents[1]


def features(df: pd.DataFrame, model: OnnxIntentModel, bins: list[int]) -> pd.DataFrame:
    p = softmax(model.logits(df.text.tolist()))
    out = pd.DataFrame({"message_id": df.message_id, "lang": df.lang, "channel": df.channel,
                        "text_length_tokens": pd.cut(df.text.map(lambda t: len(tokens(t))), bins=bins, right=False).astype(str),
                        "predicted_intent": [INTENTS[i] for i in p.argmax(1)],
                        "confidence_bucket": pd.cut(p.max(1), bins=[0, .5, .7, .9, .97, 1.01], right=False).astype(str),
                        "label": df.intent})
    return out


def dist(ref: pd.Series, cur: pd.Series):
    cats = sorted(set(ref) | set(cur))
    r = ref.value_counts().reindex(cats, fill_value=0).to_numpy()
    c = cur.value_counts().reindex(cats, fill_value=0).to_numpy()
    return r, c, cats


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--current", default="replay_shifted")
    ap.add_argument("--model", default=str(ROOT / "artifacts/candidates/baseline/model.onnx"))
    ap.add_argument("--model-version", default="1")
    ap.add_argument("--out", default="results/drift_report.json")
    ap.add_argument("--push-metrics", help="Pushgateway URL to publish intent_drift_psi for the dashboard/alert")
    ap.add_argument("--record", action="store_true")
    a = ap.parse_args()
    th = yaml.safe_load((HERE / "drift/thresholds.yaml").read_text())
    model = OnnxIntentModel(a.model)
    fx = ROOT / "data/fixtures"
    ref_df, cur_df = load_split(th["reference_window"], fx), load_split(a.current, fx)
    ref = features(ref_df, model, th["bins"]["text_length_tokens"])
    cur = features(cur_df, model, th["bins"]["text_length_tokens"])
    feats = {}
    for f in th["features"]:
        r, c, cats = dist(ref[f], cur[f])
        v = psi(r, c)
        feats[f] = {"psi": round(v, 4), "js": round(js_distance(r, c), 4),
                    "status": "alert" if v >= th["psi_alert"] else "warn" if v >= th["psi_warn"] else "ok",
                    "reference": dict(zip(cats, (r / r.sum()).round(3).tolist())),
                    "current": dict(zip(cats, (c / c.sum()).round(3).tolist()))}
    share = sum(f["status"] != "ok" for f in feats.values()) / len(feats)
    q_ref, q_cur = macro_f1(ref.label, ref.predicted_intent), macro_f1(cur.label, cur.predicted_intent)
    slices = {f"lang={v}": round(macro_f1(cur[cur.lang == v].label, cur[cur.lang == v].predicted_intent), 4)
              for v in ("en", "ar")}
    quality = {"label_coverage": 1.0, "reference_macro_f1": round(q_ref, 4), "current_macro_f1": round(q_cur, 4),
               "drop": round(q_ref - q_cur, 4), "current_slices": slices,
               "note": "fixture labels; production labels arrive with agent feedback (provisional until coverage is high)"}
    if quality["drop"] >= th["quality_drop_alert"]:
        response = "retrain_and_evaluate"
    elif any(f["status"] == "alert" for f in feats.values()) or share >= th["share_of_drifted_features_alert"]:
        response = "investigate"
    else:
        response = "none"
    report = {"method": th["method"], "threshold": {"warn": th["psi_warn"], "alert": th["psi_alert"]},
              "reference": {"window": th["reference_window"], "digest": frame_digest(ref_df), "rows": len(ref_df)},
              "current": {"window": a.current, "digest": frame_digest(cur_df), "rows": len(cur_df)},
              "model": {"version": a.model_version, "digest": model.digest}, "features": feats,
              "share_of_drifted_features": round(share, 3), "quality": quality,
              "response": {"action": response, "owner": th["owner"],
                           "playbook": th["responses"].get("quality_drop" if response == "retrain_and_evaluate"
                                                           else "input_drift_only", "")}}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(report, indent=2, ensure_ascii=False))
    for f, v in feats.items():
        print(f"{f:20} PSI {v['psi']:7.4f}  JS {v['js']:6.4f}  {v['status']}")
    print(f"realized macro F1 {q_ref:.4f} -> {q_cur:.4f} (drop {q_ref - q_cur:+.4f}); Arabic slice {slices['lang=ar']}")
    print(f"response: {response} (owner {th['owner']})")
    if a.push_metrics:
        from prometheus_client import CollectorRegistry, Gauge, push_to_gateway

        reg = CollectorRegistry()
        g = Gauge("intent_drift_psi", "PSI vs pinned reference", ["feature", "window"], registry=reg)
        for f, v in feats.items():
            g.labels(f, a.current).set(v["psi"])
        Gauge("intent_realized_f1_drop", "Realized macro-F1 drop", registry=reg).set(quality["drop"])
        push_to_gateway(a.push_metrics, job="intent-drift", registry=reg)
    if a.record:
        from mlopslab.evidence import record

        record("C09.1", "drift_report", {"method": report["method"], "threshold": report["threshold"],
                                         "features": {k: {kk: v[kk] for kk in ("psi", "js", "status")} for k, v in feats.items()},
                                         "quality": quality, "response": report["response"],
                                         "reference": report["reference"], "current": report["current"]})


if __name__ == "__main__":
    main()
