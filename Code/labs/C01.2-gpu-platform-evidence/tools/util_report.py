#!/usr/bin/env python3
# Tahakom MLOps course v6.5
"""Compare GPU_UTIL with SM_ACTIVE per pod and record the interpretation.

    PROM_URL=http://localhost:9090 python tools/util_report.py --live --window 5m
    python tools/util_report.py --csv fixtures/recorded_dcgm.csv          # CPU route
"""
from __future__ import annotations

import argparse
import csv
import math
import statistics
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from mlopslab.evidence import record  # noqa: E402


def reading(raw, limit):
    try:
        v = float(raw)
    except (ValueError, TypeError):
        return math.nan
    return v if 0 <= v <= limit else math.nan


def from_csv(path: str) -> dict[str, dict]:
    agg: dict[str, dict] = defaultdict(lambda: defaultdict(list))
    with open(path) as f:
        for row in csv.DictReader(f):
            key = f"{row['namespace']}/{row['pod']}"
            agg[key]["util"].append(float(row.get("DCGM_FI_DEV_GPU_UTIL") or "nan"))
            agg[key]["sm"].append(float(row.get("DCGM_FI_PROF_SM_ACTIVE") or "nan"))
            agg[key]["fb"].append(float(row.get("DCGM_FI_DEV_FB_USED") or "nan"))
    return {k: {"gpu_util_pct": statistics.mean(v["util"]), "sm_active": statistics.mean(v["sm"]),
                "fb_used_mib": statistics.mean(v["fb"])} for k, v in agg.items()}


def from_prom(window: str) -> dict[str, dict]:
    from promql import query

    out: dict[str, dict] = defaultdict(dict)
    for metric, field in [("DCGM_FI_DEV_GPU_UTIL", "gpu_util_pct"), ("DCGM_FI_PROF_SM_ACTIVE", "sm_active"),
                          ("DCGM_FI_DEV_FB_USED", "fb_used_mib"), ("DCGM_FI_DEV_POWER_USAGE", "power_w")]:
        for s in query(f'avg by (namespace, pod) (avg_over_time({metric}{{pod!~"|nvidia-dcgm-exporter.*"}}[{window}]))'):
            key = f"{s['metric'].get('namespace')}/{s['metric'].get('pod')}"
            out[key][field] = float(s["value"][1])
    return dict(out)


def classify(r: dict) -> str:
    for key, limit in (("gpu_util_pct", 100), ("sm_active", 1)):
        x = r.get(key)
        if type(x) not in (float, int) or not math.isfinite(x) or not 0 <= x <= limit:
            return f"insufficient telemetry: check {key}"
    if r["gpu_util_pct"] < 5:
        return "low GPU utilization: check allocation and demand"
    sm = r["sm_active"]
    if sm < 0.20:
        return f"SM activity {sm:.3f} below 0.20: check launch gaps and batch size"
    return f"SM activity {sm:.3f} at or above 0.20: profile compute, memory and stalls"


def main() -> None:
    ap = argparse.ArgumentParser()
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--csv")
    src.add_argument("--live", action="store_true")
    ap.add_argument("--window", default="5m")
    a = ap.parse_args()
    data = from_csv(a.csv) if a.csv else from_prom(a.window)
    if any("power_w" in r and "sm_active" not in r for r in data.values()):
        print("SM activity unavailable for some Pods. Power is contextual only.")
    print(f"{'pod':40} {'GPU_UTIL %':>10} {'SM_ACTIVE':>10}  interpretation")
    table = []
    if not data:
        raise SystemExit("insufficient telemetry: no Pod measurements")
    for pod, r in sorted(data.items()):
        verdict = classify(r)
        table.append({"pod": pod, **{k: round(v, 3) if math.isfinite(v) else None for k, v in r.items()}, "interpretation": verdict})
        util, sm = r.get("gpu_util_pct"), r.get("sm_active")
        print(f"{pod:40} {str(util):>10} {str(sm):>10}  {verdict}" + (f" (power {r['power_w']:.1f} W)" if "power_w" in r else ""))
    record("C01.2", "utilization", {
        "evidence_label": "analyzed-recorded-trace" if a.csv else "measured",
        "workloads": [t["pod"] for t in table],
        "gpu_util_vs_sm_active": table,
        "method": "SM_ACTIVE where available, power as context only",
        "interpretation": "GPU_UTIL measures kernel busy time. SM_ACTIVE measures the time-averaged fraction of SMs with an active warp.",
    }, route="cpu" if a.csv else "gpu")


if __name__ == "__main__":
    main()
