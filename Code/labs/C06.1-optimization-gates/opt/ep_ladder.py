#!/usr/bin/env python3
# Tahakom MLOps course v6.6
"""Execution-provider ladder: cold start, warm latency and throughput per EP and batch size.

    python opt/ep_ladder.py --model ../../artifacts/candidates/baseline/model.onnx --out results/ladder.json
    python opt/ep_ladder.py --model model.onnx --providers CPU CUDA TensorRT --trt-cache /tmp/trt-cache

Cold start = session creation + first inference, measured in a fresh process so
caches in this process do not hide it. Run the TensorRT lane twice: the second
run loads the engine from --trt-cache and its cold start collapses. That is why
engine caching is a deployment policy, not a tuning tip.
"""
from __future__ import annotations

import argparse
import json
import statistics
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

from mlopslab import MAX_LEN

PROVIDERS = {
    "CPU": ("CPUExecutionProvider", {}),
    "CUDA": ("CUDAExecutionProvider", {}),
    "TensorRT": ("TensorrtExecutionProvider", {"trt_fp16_enable": True, "trt_engine_cache_enable": True,
                                               "trt_timing_cache_enable": True}),
}


def feeds(batch: int) -> dict:
    rng = np.random.default_rng(0)
    ids = rng.integers(1, 32768, (batch, MAX_LEN)).astype(np.int64)
    mask = np.ones_like(ids)
    mask[:, 24:] = 0
    ids[:, 24:] = 0
    return {"input_ids": ids, "attention_mask": mask}


def lane(model: str, ep: str, batches: list[int], warmup: int, iters: int, trt_cache: str) -> dict:
    """Runs inside a child process."""
    import onnxruntime as ort

    name, opts = PROVIDERS[ep]
    if ep == "TensorRT":
        opts = {**opts, "trt_engine_cache_path": trt_cache, "trt_timing_cache_path": trt_cache}
    providers = [(name, opts)] + ([("CUDAExecutionProvider", {})] if ep == "TensorRT" else []) + ["CPUExecutionProvider"]
    t0 = time.perf_counter()
    sess = ort.InferenceSession(model, providers=providers)
    sess.run(["logits"], feeds(1))
    cold = time.perf_counter() - t0
    rows = []
    for b in batches:
        f = feeds(b)
        for _ in range(warmup):
            sess.run(["logits"], f)
        lat = []
        for _ in range(iters):
            s = time.perf_counter()
            sess.run(["logits"], f)
            lat.append((time.perf_counter() - s) * 1000)
        lat.sort()
        rows.append({"batch": b, "p50_ms": round(statistics.median(lat), 3), "p99_ms": round(lat[int(0.99 * len(lat)) - 1], 3),
                     "items_per_s": round(b * 1000 / statistics.mean(lat), 1)})
    return {"ep": ep, "active_providers": sess.get_providers(), "cold_start_s": round(cold, 3), "rows": rows}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--providers", nargs="+", default=["CPU"])
    ap.add_argument("--batches", type=int, nargs="+", default=[1, 16, 64])
    ap.add_argument("--warmup", type=int, default=200)
    ap.add_argument("--iters", type=int, default=1000)
    ap.add_argument("--trt-cache", default="/tmp/trt-cache")
    ap.add_argument("--out", default="results/ladder.json")
    ap.add_argument("--_child", help=argparse.SUPPRESS)
    a = ap.parse_args()
    if a._child:
        print(json.dumps(lane(a.model, a._child, a.batches, a.warmup, a.iters, a.trt_cache)))
        return
    import onnxruntime as ort

    avail = ort.get_available_providers()
    results = []
    for ep in a.providers:
        if PROVIDERS[ep][0] not in avail:
            print(f"skip {ep}: not available ({', '.join(avail)})")
            continue
        runs = 2 if ep == "TensorRT" else 1     # second TRT run measures the engine cache
        for r in range(runs):
            out = subprocess.check_output([sys.executable, __file__, "--model", a.model, "--_child", ep,
                                           "--batches", *map(str, a.batches), "--warmup", str(a.warmup),
                                           "--iters", str(a.iters), "--trt-cache", a.trt_cache], text=True)
            res = json.loads(out.strip().splitlines()[-1])
            res["run"] = "first" if r == 0 else "cached-engine"
            results.append(res)
            for row in res["rows"]:
                print(f"{ep:9} {res['run']:13} cold {res['cold_start_s']:7.3f}s  batch {row['batch']:3d}  "
                      f"p50 {row['p50_ms']:7.3f} ms  p99 {row['p99_ms']:7.3f} ms  {row['items_per_s']:9.1f} items/s")
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps({"model": a.model, "ort_version": ort.__version__, "lanes": results}, indent=2))


if __name__ == "__main__":
    main()
