#!/usr/bin/env python3
# Tahakom MLOps course v6.7
"""Parse deepstream-app perf output, dcgmi dmon and nvidia-smi dmon into one JSON record."""
import argparse
import json
import re
import statistics
from pathlib import Path


def col_mean(path: str, col: int) -> float | None:
    vals = []
    for line in Path(path).read_text().splitlines() if Path(path).exists() else []:
        parts = line.split()
        if parts and parts[0] not in ("#", "Id", "ID") and not line.startswith("#") and len(parts) > col:
            try:
                vals.append(float(parts[col]))
            except ValueError:
                pass
    return round(statistics.mean(vals), 3) if vals else None


def main() -> None:
    ap = argparse.ArgumentParser()
    for k in ("log", "dcgm", "smi", "out", "precision"):
        ap.add_argument(f"--{k}", required=True)
    ap.add_argument("--sources", type=int, required=True)
    ap.add_argument("--interval", type=int, required=True)
    a = ap.parse_args()
    # "**PERF:  29.97 (29.85)  30.01 (29.90) ..." -> current fps per stream (average in brackets)
    perf = [list(map(float, re.findall(r"([\d.]+) \(", line))) for line in Path(a.log).read_text().splitlines()
            if line.startswith("**PERF:")]
    perf = [p for p in perf if len(p) == a.sources][2:]           # drop the first two warm-up intervals
    per_stream = [statistics.mean(col) for col in zip(*perf)] if perf else []
    rec = {"sources": a.sources, "precision": a.precision, "interval": a.interval,
           "fps_per_stream_mean": round(statistics.mean(per_stream), 2) if per_stream else None,
           "fps_per_stream_min": round(min(per_stream), 2) if per_stream else None,
           "sm_active": col_mean(a.dcgm, 2), "tensor_active": col_mean(a.dcgm, 3),
           "dec_util_pct": col_mean(a.smi, 4)}
    Path(a.out).write_text(json.dumps(rec, indent=2))
    print(json.dumps(rec))


if __name__ == "__main__":
    main()
