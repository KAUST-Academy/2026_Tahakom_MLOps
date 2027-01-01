#!/usr/bin/env python3
# Tahakom MLOps course v6.5
"""Weekly GPU showback per namespace: allocated vs actually used GPU-hours.

    PROM_URL=http://localhost:9090 python tools/showback.py --range 7d
    python tools/showback.py --csv fixtures/recorded_dcgm.csv --step-s 15    # CPU route

allocated: GPU requests held by pods (kube-state-metrics), whether used or not
used:      GPU-time with any framebuffer in use (DCGM_FI_DEV_FB_USED > 0)
busy:      SM-active-weighted GPU time (DCGM_FI_PROF_SM_ACTIVE) - the honest one
"""
from __future__ import annotations

import argparse
import csv
import math
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from mlopslab.evidence import record  # noqa: E402

QUERIES = {
    "allocated_gpu_h": (
        'sum by (namespace) (sum_over_time(sum by (namespace) '
        '(kube_pod_container_resource_requests{resource="nvidia_com_gpu"})[{r}:1m])) / 60'
    ),
    "used_gpu_h": (
        'sum by (namespace) (sum_over_time(count by (namespace) '
        '(DCGM_FI_DEV_FB_USED{pod!~"|nvidia-dcgm-exporter.*"} > 0)[{r}:1m])) / 60'
    ),
    "busy_gpu_h": (
        'sum by (namespace) (sum_over_time(sum by (namespace) '
        '(DCGM_FI_PROF_SM_ACTIVE{pod!~"|nvidia-dcgm-exporter.*"})[{r}:1m])) / 60'
    ),
}


def from_prom(rng: str) -> dict:
    from promql import query

    rows: dict = defaultdict(dict)
    for col, q in QUERIES.items():
        for s in query(q.replace("{r}", rng)):
            rows[s["metric"].get("namespace", "unknown")][col] = valid(s["value"][1])
    return rows


def valid(raw):
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) and value >= 0 else None


def from_csv(path: str, step_s: int) -> dict:
    if step_s <= 0:
        raise ValueError("step-s must be positive")
    rows = defaultdict(lambda: dict.fromkeys(QUERIES, 0.0))
    with open(path) as f:
        for r in csv.DictReader(f):
            row = rows[r["namespace"]]
            h = step_s / 3600
            row["allocated_gpu_h"] += h
            fb = valid(r.get("DCGM_FI_DEV_FB_USED"))
            sm = valid(r.get("DCGM_FI_PROF_SM_ACTIVE"))
            for key, v in (("used_gpu_h", None if fb is None else float(fb > 0)),
                           ("busy_gpu_h", sm if sm is not None and sm <= 1 else None)):
                if v is None:
                    row[key] = None
                elif row[key] is not None:
                    row[key] += h * v
    return dict(rows)


def display(v, fmt=".2f"):
    return "unknown" if v is None else format(v, fmt)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--range", default="7d")
    ap.add_argument("--csv")
    ap.add_argument("--step-s", type=int, default=15)
    a = ap.parse_args()
    rows = from_csv(a.csv, a.step_s) if a.csv else from_prom(a.range)
    table = []
    print(f"{'namespace':14} {'allocated h':>12} {'used h':>8} {'busy h':>8} {'efficiency':>10}")
    for ns, r in sorted(rows.items()):
        hours = {k: r.get(k) for k in QUERIES}
        alloc, used, busy = (hours[k] for k in QUERIES)
        eff = busy / alloc if alloc and busy is not None else None
        coverage = sum(v is not None for v in hours.values())
        table.append({"namespace": ns, **hours, "metrics_available": coverage,
                      "efficiency": None if eff is None else round(eff, 3)})
        print(f"{ns:14} {display(alloc):>12} {display(used):>8} {display(busy):>8} "
              f"{display(eff, '.1%'):>10}  {coverage}/3 metrics")
    if not table:
        raise SystemExit("No measurements available. Efficiency unknown.")
    record("C01.2", "showback", {"evidence_label": "analyzed-recorded-trace" if a.csv else "measured",
                                 "query": QUERIES, "range": a.range, "rows": table})


if __name__ == "__main__":
    main()
