#!/usr/bin/env python3
# Tahakom MLOps course v6.4
"""Capacity worksheet: two ceilings (decode and inference) and the operating point.

    python tools/capacity.py --runs results/run-*.json --target-fps 30 --headroom 0.2
    python tools/capacity.py --runs fixtures/worksheet_inputs.json --target-fps 30   # CPU route

For each run the decode ceiling is sources x (100 / DEC%) x (fps / target) and the compute ceiling
sources x fps_achieved / target_fps (below 98% of target) or sources / SM_active
(within 2% of target or higher). Apply headroom to the lower estimate.
Below 98% of target or within a 1% tie, profile both stages to identify the bottleneck.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from mlopslab.evidence import record


def load(paths):
    rows = []
    for p in paths:
        d = json.loads(Path(p).read_text())
        rows.extend(d if isinstance(d, list) else d.get("runs", [d]))
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs="+", required=True)
    ap.add_argument("--target-fps", type=float, default=30)
    ap.add_argument("--headroom", type=float, default=0.2)
    a = ap.parse_args()
    if not 0 <= a.headroom < 1 or not 0 < a.target_fps < float("inf"):
        ap.error("use 0 <= headroom < 1 and a positive finite target FPS")
    rows = load(a.runs)
    out = []
    for r in rows:
        n, fps = r["sources"], r["fps_per_stream_mean"]
        if type(fps) not in (int, float) or not 0 < fps < float("inf"):
            print(f"{n} sources: missing or invalid FPS, skipping run")
            continue
        util = r.get("dec_util_pct")
        if type(util) not in (int, float) or not 0 < util <= 100:
            print(f"{n} sources: unknown decode ceiling, skipping run")
            continue
        decode = n * (100 / util) * (fps / a.target_fps)
        if fps < a.target_fps * 0.98:
            compute = n * fps / a.target_fps
        else:
            sm = r.get("sm_active")
            if type(sm) not in (int, float) or not 0 < sm <= 1:
                print(f"{n} sources: unknown compute ceiling, skipping run")
                continue
            compute = n / sm
        bound = "undetermined"
        if fps >= a.target_fps * 0.98 and abs(decode - compute) > 0.01 * max(decode, compute):
            bound = "decode" if decode < compute else "inference"
        cap = int(min(decode, compute) * (1 - a.headroom))
        out.append({**r, "decode_ceiling_streams": round(decode, 1), "compute_ceiling_streams": round(compute, 1),
                    "bottleneck": bound, "capacity_at_target_fps": cap})
        print(f"{n:3d} src {r['precision']:4} i{r['interval']}: {fps:6.2f} fps/stream  DEC {r.get('dec_util_pct')}%  "
              f"SM {r.get('sm_active')}  -> decode ceiling {decode:6.1f}, compute ceiling {compute:6.1f}, "
              f"bound by {bound}, capacity {cap} streams @ {a.target_fps:g} fps with {a.headroom:.0%} headroom")
    if not out:
        raise SystemExit("No usable runs. Capacity is unknown.")
    best = max(out, key=lambda x: x["capacity_at_target_fps"])
    record("C06.2", "capacity", {
        "evidence_label": best.get("evidence_label", "measured"), "target_fps": a.target_fps,
        "streams": best["capacity_at_target_fps"], "fps_per_stream": best["fps_per_stream_mean"],
        "bottleneck": best["bottleneck"], "headroom_pct": int(a.headroom * 100), "runs": out,
        "chosen_config": {k: best[k] for k in ("precision", "interval")}})


if __name__ == "__main__":
    main()
