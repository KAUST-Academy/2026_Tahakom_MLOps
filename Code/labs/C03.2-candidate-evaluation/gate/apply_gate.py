#!/usr/bin/env python3
# Tahakom MLOps course v6.4
"""Apply the written acceptance rule to an evaluation report and record the decision.

    python gate/apply_gate.py --report report/report.json --rule gate/acceptance_rule.yaml
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import yaml

from mlopslab.data import file_digest
from mlopslab.evidence import record


def check(report: dict, rule: dict) -> list[dict]:
    r = rule["candidate_must"]
    base, cand = report["candidates"]["baseline"], report["candidates"]["candidate"]
    out = []

    def add(name, value, limit, ok):
        out.append({"criterion": name, "value": value, "limit": limit, "pass": bool(ok)})

    add("overall_macro_f1", cand["overall"]["macro_f1"], f">= {r['overall_macro_f1_min']}",
        cand["overall"]["macro_f1"] >= r["overall_macro_f1_min"])
    lo = report["paired_delta_macro_f1"]["ci"][0]
    add("non_inferiority (delta CI low)", lo, f">= -{r['non_inferiority_margin']}", lo >= -r["non_inferiority_margin"])
    for sl, lim in r["slices"].items():
        cv, bv = cand["slices"][sl]["macro_f1"], base["slices"][sl]["macro_f1"]
        add(f"slice {sl} f1", cv, f">= {lim['macro_f1_min']}", cv >= lim["macro_f1_min"])
        add(f"slice {sl} drop vs baseline", round(bv - cv, 4), f"<= {lim['max_drop_vs_baseline']}",
            bv - cv <= lim["max_drop_vs_baseline"])
    add("ece_after_scaling", cand["calibration"]["ece_after"], f"<= {r['calibration_ece_after_max']}",
        cand["calibration"]["ece_after"] <= r["calibration_ece_after_max"])
    for p, lim in r["robustness_flip_rate_max"].items():
        v = cand["robustness"][p]["flip_rate"]
        add(f"robustness {p} flip rate", v, f"<= {lim}", v <= lim)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", default="report/report.json")
    ap.add_argument("--rule", default="gate/acceptance_rule.yaml")
    a = ap.parse_args()
    report = json.loads(Path(a.report).read_text())
    rule = yaml.safe_load(Path(a.rule).read_text())
    results = check(report, rule)
    verdict = "PROMOTE" if all(x["pass"] for x in results) else "KEEP_BASELINE"
    for x in results:
        print(f"{'PASS' if x['pass'] else 'FAIL'}  {x['criterion']:38} {x['value']!s:>8}  {x['limit']}")
    print(f"\nverdict: {verdict}")
    cand, base = report["candidates"]["candidate"], report["candidates"]["baseline"]
    record("C03.2", "evaluation_report", {
        "candidates": {k: {"run_id": v["run_id"], "model_id": v["model_id"], "model_digest": v["model_digest"]}
                       for k, v in report["candidates"].items()},
        "overall": {k: v["overall"] for k, v in report["candidates"].items()},
        "slices": {k: v["slices"] for k, v in report["candidates"].items()},
        "calibration": {k: v["calibration"] for k, v in report["candidates"].items()},
        "robustness": {k: v["robustness"] for k, v in report["candidates"].items()},
        "paired_delta": report["paired_delta_macro_f1"], "test_digest": report["test_digest"],
        "report_digest": file_digest(a.report), "mlflow_run_id": report.get("mlflow_run_id"),
        "mlflow_validation": report.get("mlflow_validation"),
    })
    record("C03.2", "gate_decision", {
        "rule": {"file": a.rule, "version": rule["rule_version"], "digest": file_digest(a.rule)},
        "criteria": results, "verdict": verdict,
        "candidate": {"model_id": cand["model_id"], "run_id": cand["run_id"]},
        "baseline": {"model_id": base["model_id"], "run_id": base["run_id"]},
        "winner": cand["model_id"] if verdict == "PROMOTE" else base["model_id"],
    })


if __name__ == "__main__":
    main()
