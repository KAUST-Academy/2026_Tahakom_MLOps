#!/usr/bin/env python3
# Tahakom MLOps course v6.4
"""Tier-1 latency inside Triton while tier 2 overloads it (Step 3).

    python tools/triton_priority.py --label NONE       # both tiers send priority 2
    python tools/triton_priority.py --label REJECT     # tier 1 sends priority 1
    python tools/triton_priority.py --label DELAY      # after the switch in config.pbtxt

Both tiers call slow_intent directly (KServe v2 JSON). Tier 1 sends one row, tier 2 a full batch of 32.
Tier 2 runs in its own process, so that the client does not delay tier 1.
"""
from __future__ import annotations

import argparse
import asyncio
import time
from concurrent.futures import ProcessPoolExecutor

import httpx
from overload import summary

from mlopslab.evidence import record


async def drive(url: str, rows: int, priority: int, conc: int, seconds: float) -> list:
    body = {"parameters": {"priority": priority},
            "inputs": [{"name": "x", "shape": [rows, 1], "datatype": "FP32", "data": [0.0] * rows}]}
    out: list = []
    stop = time.perf_counter() + seconds
    async with httpx.AsyncClient(timeout=30, limits=httpx.Limits(max_connections=None)) as c:
        async def one():
            while time.perf_counter() < stop:
                t0 = time.perf_counter()
                try:
                    code = (await c.post(f"{url}/v2/models/slow_intent/infer", json=body)).status_code
                except httpx.HTTPError:
                    code = 0
                out.append((code, (time.perf_counter() - t0) * 1000))
                if code != 200:
                    await asyncio.sleep(0.05)              # a refused client backs off
        await asyncio.gather(*[one() for _ in range(conc)])
    return out


def run(*args) -> list:
    return asyncio.run(drive(*args))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:8000")
    ap.add_argument("--label", choices=["NONE", "REJECT", "DELAY"], required=True, help="the queue policy under test")
    ap.add_argument("--seconds", type=float, default=20)
    ap.add_argument("--t1-concurrency", type=int, default=2)
    ap.add_argument("--t2-concurrency", type=int, default=120)
    a = ap.parse_args()
    p1 = 2 if a.label == "NONE" else 1
    alone = summary(run(a.url, 1, p1, a.t1_concurrency, 5))
    with ProcessPoolExecutor(2) as pool:
        t2 = pool.submit(run, a.url, 32, 2, a.t2_concurrency, a.seconds + 2)
        time.sleep(1)                                      # the queue is full before tier 1 starts
        t1 = pool.submit(run, a.url, 1, p1, a.t1_concurrency, a.seconds)
        t1, t2 = summary(t1.result()), summary(t2.result())
    print("tier 1 alone:   ", alone)
    print("tier 1 overload:", t1)
    print("tier 2 overload:", t2)
    record("C05.2", f"triton_priority_{a.label.lower()}", {"policy": a.label, "tier1_alone": alone, "tier1": t1, "tier2": t2},
           route="gpu")


if __name__ == "__main__":
    main()
