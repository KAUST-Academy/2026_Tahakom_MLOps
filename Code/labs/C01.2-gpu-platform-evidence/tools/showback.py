#!/usr/bin/env python3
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
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from mlopslab.evidence import record  # noqa: E402

# A GPU that no pod holds is reported under the exporter's own pod: leave it out.
QUERIES = {
    "allocated_gpu_h": 'sum by (namespace) (sum_over_time(sum by (namespace) '
                       '(kube_pod_container_resource_requests{resource="nvidia_com_gpu"})[{r}:1m])) / 60',
    "used_gpu_h": 'sum by (namespace) (sum_over_time(count by (namespace) (DCGM_FI_DEV_FB_USED{pod!~"|nvidia-dcgm-exporter.*"} > 0)[{r}:1m])) / 60',
    "busy_gpu_h": 'sum by (namespace) (sum_over_time(sum by (namespace) (DCGM_FI_PROF_SM_ACTIVE{pod!~"|nvidia-dcgm-exporter.*"})[{r}:1m])) / 60',
}


def from_prom(rng: str) -> dict:
    from promql import query

    rows: dict = defaultdict(dict)
    for col, q in QUERIES.items():
        for s in query(q.replace("{r}", rng)):
            rows[s["metric"].get("namespace", "unknown")][col] = round(float(s["value"][1]), 2)
    return rows


def from_csv(path: str, step_s: int) -> dict:
    rows: dict = defaultdict(lambda: defaultdict(float))
    with open(path) as f:
        for r in csv.DictReader(f):
            ns = r["namespace"]
            h = step_s / 3600
            rows[ns]["allocated_gpu_h"] += h
            rows[ns]["used_gpu_h"] += h * (float(r["DCGM_FI_DEV_FB_USED"]) > 0)
            rows[ns]["busy_gpu_h"] += h * float(r["DCGM_FI_PROF_SM_ACTIVE"])
    return {ns: {k: round(v, 3) for k, v in cols.items()} for ns, cols in rows.items()}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--range", default="7d")
    ap.add_argument("--csv")
    ap.add_argument("--step-s", type=int, default=15)
    a = ap.parse_args()
    rows = from_csv(a.csv, a.step_s) if a.csv else from_prom(a.range)
    table = []
    busy = any("busy_gpu_h" in r for r in rows.values())
    if not busy:
        print("no SM_ACTIVE from this GPU: busy hours and efficiency are not measured")
    print(f"{'namespace':14} {'allocated h':>12} {'used h':>8} {'busy h':>8} {'efficiency':>10}")
    for ns, r in sorted(rows.items()):
        eff = r.get("busy_gpu_h", 0) / r["allocated_gpu_h"] if r.get("allocated_gpu_h") else 0
        table.append({"namespace": ns, **r, "efficiency": round(eff, 3) if busy else None})
        print(f"{ns:14} {r.get('allocated_gpu_h', 0):12.2f} {r.get('used_gpu_h', 0):8.2f} "
              + (f"{r.get('busy_gpu_h', 0):8.2f} {eff:10.1%}" if busy else f"{'n/a':>8} {'n/a':>10}"))
    record("C01.2", "showback", {"evidence_label": "analyzed-recorded-trace" if a.csv else "measured",
                                 "query": QUERIES, "range": a.range, "rows": table})


if __name__ == "__main__":
    main()
