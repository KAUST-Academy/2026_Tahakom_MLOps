#!/usr/bin/env python3
"""Compare GPU_UTIL with SM_ACTIVE per pod and record the interpretation.

    PROM_URL=http://localhost:9090 python tools/util_report.py --live --window 5m
    python tools/util_report.py --csv fixtures/recorded_dcgm.csv          # CPU route
"""
from __future__ import annotations

import argparse
import csv
import statistics
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from mlopslab.evidence import record  # noqa: E402


def from_csv(path: str) -> dict[str, dict]:
    agg: dict[str, dict] = defaultdict(lambda: defaultdict(list))
    with open(path) as f:
        for row in csv.DictReader(f):
            key = f"{row['namespace']}/{row['pod']}"
            agg[key]["util"].append(float(row["DCGM_FI_DEV_GPU_UTIL"]))
            agg[key]["sm"].append(float(row["DCGM_FI_PROF_SM_ACTIVE"]))
            agg[key]["fb"].append(float(row["DCGM_FI_DEV_FB_USED"]))
    return {k: {"gpu_util_pct": statistics.mean(v["util"]), "sm_active": statistics.mean(v["sm"]),
                "fb_used_mib": statistics.mean(v["fb"])} for k, v in agg.items()}


def from_prom(window: str) -> dict[str, dict]:
    from promql import query

    out: dict[str, dict] = defaultdict(dict)
    for metric, field in [("DCGM_FI_DEV_GPU_UTIL", "gpu_util_pct"), ("DCGM_FI_PROF_SM_ACTIVE", "sm_active"),
                          ("DCGM_FI_DEV_FB_USED", "fb_used_mib")]:
        for s in query(f'avg by (namespace, pod) (avg_over_time({metric}{{pod!=""}}[{window}]))'):
            key = f"{s['metric'].get('namespace')}/{s['metric'].get('pod')}"
            out[key][field] = float(s["value"][1])
    return dict(out)


def classify(r: dict) -> str:
    if r["gpu_util_pct"] < 5:
        return "idle allocation: GPU held but unused (efficiency ticket, not an outage)"
    if r["sm_active"] < 0.2:
        return "busy but starved: kernels resident, SMs mostly idle (launch-bound or tiny batches)"
    return "compute-bound: SMs genuinely busy"


def main() -> None:
    ap = argparse.ArgumentParser()
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--csv")
    src.add_argument("--live", action="store_true")
    ap.add_argument("--window", default="5m")
    a = ap.parse_args()
    data = from_csv(a.csv) if a.csv else from_prom(a.window)
    print(f"{'pod':40} {'GPU_UTIL %':>10} {'SM_ACTIVE':>10}  interpretation")
    table = []
    for pod, r in sorted(data.items()):
        verdict = classify(r)
        table.append({"pod": pod, **{k: round(v, 3) for k, v in r.items()}, "interpretation": verdict})
        print(f"{pod:40} {r['gpu_util_pct']:10.1f} {r['sm_active']:10.3f}  {verdict}")
    record("C01.2", "utilization", {
        "evidence_label": "analyzed-recorded-trace" if a.csv else "measured",
        "workloads": [t["pod"] for t in table],
        "gpu_util_vs_sm_active": table,
        "interpretation": "GPU_UTIL only says a kernel was resident; SM_ACTIVE shows how much of the GPU worked.",
    }, route="cpu" if a.csv else "gpu")


if __name__ == "__main__":
    main()
