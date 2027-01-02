#!/usr/bin/env python3
# Tahakom MLOps course v6.7
"""How much training time does checkpointing cost on *this* storage?

    python tools/stall_budget.py --params 7e9 --write-mbps 450 --interval-min 30
    python tools/stall_budget.py --params 66e6 --from-evidence          # uses io_benchmark.json

Checkpoint size for mixed-precision Adam = params x (2 bf16 weights + 4 fp32
master + 8 fp32 Adam moments) = 14 bytes/param, plus a small fixed overhead.
Weights-only (inference/export) = 2 bytes/param.

Why 14 here and 16 in the Day 3 ZeRO chart: training *memory* also holds the
gradients (2 bytes/param in bf16), so the in-memory state is 2 + 2 + 12 = 16
bytes/param (the ZeRO paper's model). A checkpoint does not save gradients:
the first backward pass after a restore recomputes them. Both figures assume
Adam; SGD with momentum keeps one moment (10 saved, 12 in memory).

A synchronous save stalls every rank for size / bandwidth. An asynchronous
save (torch.distributed.checkpoint.async_save) stalls only for the device-to-
host copy, so the course models it as size / host_copy_bw (default 10 GB/s).
"""
from __future__ import annotations

import argparse
import json

from mlopslab.evidence import EVIDENCE_DIR, record

BYTES_PER_PARAM = {"adam-mixed": 14, "sgd-momentum-mixed": 10, "weights-bf16": 2, "weights-fp32": 4}
IN_MEMORY_BYTES_PER_PARAM = {"adam-mixed": 16, "sgd-momentum-mixed": 12}   # + gradients (Day 3 ZeRO)


def budget(params: float, write_mbps: float, interval_min: float, kind: str = "adam-mixed",
           host_copy_gbps: float = 10.0, overhead_mb: float = 50.0) -> dict:
    size_b = params * BYTES_PER_PARAM[kind] + overhead_mb * 1e6
    sync_s = size_b / (write_mbps * 1e6)
    async_s = size_b / (host_copy_gbps * 1e9)
    interval_s = interval_min * 60
    return {
        "checkpoint_bytes": int(size_b),
        "bytes_per_param_saved": BYTES_PER_PARAM[kind],          # in memory: IN_MEMORY_BYTES_PER_PARAM
        "write_bw_mbps": write_mbps,
        "interval_min": interval_min,
        "stall_s": round(sync_s, 2),
        "stall_pct": round(100 * sync_s / (interval_s + sync_s), 2),
        "async_stall_s": round(async_s, 2),
        "async_stall_pct": round(100 * async_s / (interval_s + async_s), 3),
        # Expected lost work after a failure is half an interval plus the restart cost.
        "expected_rework_min_per_failure": round(interval_min / 2, 1),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--params", type=float, required=True)
    ap.add_argument("--kind", choices=list(BYTES_PER_PARAM), default="adam-mixed")
    ap.add_argument("--write-mbps", type=float, help="write throughput in decimal MB/s (bytes per second divided by 1e6)")
    ap.add_argument("--from-evidence", action="store_true", help="read ckpt_write_mbps_median from io_benchmark")
    ap.add_argument("--interval-min", type=float, default=30)
    a = ap.parse_args()
    bw = a.write_mbps
    label = "calculated"
    if a.from_evidence:
        doc = json.loads((EVIDENCE_DIR / "C01.2" / "io_benchmark.json").read_text())
        bw = doc["data"]["results"]["ckpt_write_mbps_median"]
        if doc.get("evidence_label") == "measured-cached":
            label = "calculated-from-cached"
    if not bw:
        ap.error("--write-mbps or --from-evidence is required")
    res = budget(a.params, bw, a.interval_min, a.kind)
    print(json.dumps(res, indent=2))
    record("C01.2", "stall_budget", {"params": a.params, "kind": a.kind, **res, "evidence_label": label})


if __name__ == "__main__":
    main()
