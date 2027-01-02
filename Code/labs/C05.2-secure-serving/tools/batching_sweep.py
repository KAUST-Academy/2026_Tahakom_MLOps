#!/usr/bin/env python3
# Tahakom MLOps course v6.7
"""Sweep batching settings of the reference server under a p99 objective (CPU route).

    python tools/batching_sweep.py --model ../../artifacts/candidates/baseline/model.onnx --slo-ms 50

For each (MAX_BATCH, MAX_WAIT_MS) it starts the server, runs a short closed-loop
load at a fixed concurrency and keeps the configurations that meet the p99
objective. GPU route: use Triton Model Analyzer with triton/ma.yaml instead;
the evidence format is the same.
"""
from __future__ import annotations

import argparse
import asyncio
import itertools
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx

from mlopslab.evidence import record

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "labs/C05.1-serving-platforms/bench"))
from load import level  # noqa: E402


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


async def measure(url: str, conc: int, seconds: float) -> dict:
    from mlopslab.data import load_split

    texts = load_split("test", ROOT / "data/fixtures").text.tolist()
    async with httpx.AsyncClient(timeout=10) as c:
        await level(c, "ref", url, texts, 2, 1)
        return await level(c, "ref", url, texts, conc, seconds)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=str(ROOT / "artifacts/candidates/baseline/model.onnx"))
    ap.add_argument("--batches", type=int, nargs="+", default=[1, 8, 32])
    ap.add_argument("--waits", type=float, nargs="+", default=[0, 2, 8])
    ap.add_argument("--concurrency", type=int, default=16)
    ap.add_argument("--seconds", type=float, default=6)
    ap.add_argument("--slo-ms", type=float, default=50)
    a = ap.parse_args()
    rows = []
    for mb, wait in itertools.product(a.batches, a.waits):
        if mb == 1 and wait:
            continue
        port = free_port()
        env = {**os.environ, "MODEL_PATH": a.model, "MAX_BATCH": str(mb), "MAX_WAIT_MS": str(wait),
               "MODEL_VERSION": f"sweep-b{mb}-w{wait}", "LOG_LEVEL": "WARNING"}
        proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "mlopslab.serve:app", "--port", str(port),
                                 "--log-level", "warning"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            url = f"http://127.0.0.1:{port}"
            for _ in range(60):
                try:
                    if httpx.get(url + "/readyz", timeout=1).status_code == 200:
                        break
                except httpx.HTTPError:
                    time.sleep(0.25)
            r = asyncio.run(measure(url, a.concurrency, a.seconds))
        finally:
            proc.terminate()
            proc.wait()
        row = {"max_batch": mb, "max_wait_ms": wait, **r, "meets_slo": r["p99_ms"] <= a.slo_ms}
        rows.append(row)
        print(f"batch {mb:3d} wait {wait:4.1f} ms: {r['throughput_rps']:7.1f} rps  p99 {r['p99_ms']:7.2f} ms  "
              f"{'OK' if row['meets_slo'] else 'over SLO'}")
    ok = [r for r in rows if r["meets_slo"]]
    slo_met = bool(ok)
    best = max(ok or rows, key=lambda r: r["throughput_rps"])
    if slo_met:
        print(f"chosen: batch {best['max_batch']} wait {best['max_wait_ms']} ms")
    else:
        print(f"WARNING: no configuration meets the {a.slo_ms:g} ms p99 SLO at concurrency {a.concurrency}. "
              f"Best throughput was batch {best['max_batch']} wait {best['max_wait_ms']} ms, which does NOT meet it. "
              "Relax the SLO (e.g. --slo-ms 100 on a laptop), lower the concurrency, or add capacity.")
    record("C05.2", "batching_sweep", {"slo_ms": a.slo_ms, "concurrency": a.concurrency, "configs": rows,
                                       "slo_met": slo_met, "chosen": best,
                                       "note": "" if slo_met else "no config met the SLO; chosen = best throughput"})


if __name__ == "__main__":
    main()
