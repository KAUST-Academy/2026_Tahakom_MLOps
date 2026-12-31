#!/usr/bin/env python3
# Tahakom MLOps course v6.4
"""Write fixtures/recorded_dcgm.csv: a reference DCGM trace for the CPU route.

It is a *synthetic reference trace* shaped like an L4 running the two workloads
in workloads/gpu_load.py (values follow the published metric definitions, not a
measurement). Evidence produced from it is labelled `analyzed-recorded-trace`.
"""
import csv
import math
import random
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "fixtures" / "recorded_dcgm.csv"


def main():
    rng = random.Random(7)
    rows = []
    for pod, ns, util, sm, fb in [("load-matmul-x7k2p", "team-a", 99, 0.93, 9800),
                                  ("load-tiny-q4m8d", "team-a", 98, 0.012, 1100),
                                  ("notebook-idle-3", "team-b", 0, 0.0, 14200)]:
        for t in range(0, 300, 15):
            jitter = math.sin(t / 30) * 0.5
            rows.append({
                "timestamp": t, "namespace": ns, "pod": pod, "gpu": "GPU-0f3c-l4",
                "DCGM_FI_DEV_GPU_UTIL": max(0, min(100, round(util + rng.uniform(-1.5, 1) + jitter))),
                "DCGM_FI_PROF_SM_ACTIVE": round(max(0.0, sm + rng.uniform(-0.02, 0.02) * (sm > 0.1)), 4),
                "DCGM_FI_DEV_FB_USED": fb + rng.randint(-40, 40) * (fb > 0),
                "DCGM_FI_DEV_POWER_USAGE": round(16 + 52 * sm + rng.uniform(-1, 1), 1) if util else 16.2,
            })
    OUT.parent.mkdir(exist_ok=True)
    with open(OUT, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {OUT} ({len(rows)} rows)")


if __name__ == "__main__":
    main()
