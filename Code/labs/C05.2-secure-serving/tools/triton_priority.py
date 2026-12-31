#!/usr/bin/env python3
"""Tier-1 latency inside Triton while tier 2 overloads it (Step 3, GPU route).

    python tools/triton_priority.py --url http://localhost:8000 --label REJECT --seconds 20

Both tiers call icop_intent_onnx directly (KServe v2 JSON, token ids). Tier 1 sends one row with
priority 1, tier 2 sends 32 rows with priority 2. Run it once per queue policy of triton/priority.pbtxt;
each run records tier-1 and tier-2 p99 and the status codes.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import random
import time

import httpx
from overload import summary

from mlopslab import MAX_LEN, VOCAB_BUCKETS
from mlopslab.evidence import record


def body(rows: int, priority: int) -> bytes:
    rng = random.Random(priority)
    ids = [rng.randrange(1, VOCAB_BUCKETS) for _ in range(rows * MAX_LEN)]
    return json.dumps({"parameters": {"priority": priority}, "inputs": [
        {"name": "input_ids", "shape": [rows, MAX_LEN], "datatype": "INT64", "data": ids},
        {"name": "attention_mask", "shape": [rows, MAX_LEN], "datatype": "INT64", "data": [1] * len(ids)}]}).encode()


async def drive(client, url, payload, conc, stop, out: list):
    async def one():
        while time.perf_counter() < stop:
            t0 = time.perf_counter()
            try:
                code = (await client.post(url, content=payload)).status_code
            except httpx.HTTPError:
                code = 0
            out.append((code, (time.perf_counter() - t0) * 1000))
    await asyncio.gather(*[one() for _ in range(conc)])


async def main_async(a) -> tuple[dict, dict, dict]:
    url = f"{a.url}/v2/models/icop_intent_onnx/infer"
    t1_body, t2_body = body(1, 1), body(32, 2)
    alone, t1, t2 = [], [], []
    async with httpx.AsyncClient(timeout=10, limits=httpx.Limits(max_connections=None)) as c:
        await drive(c, url, t1_body, a.t1_concurrency, time.perf_counter() + 5, alone)
        stop = time.perf_counter() + a.seconds
        await asyncio.gather(drive(c, url, t1_body, a.t1_concurrency, stop, t1),
                             drive(c, url, t2_body, a.t2_concurrency, stop, t2))
    return summary(alone), summary(t1), summary(t2)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:8000")
    ap.add_argument("--label", required=True, help="the queue policy of priority 2: REJECT or DELAY")
    ap.add_argument("--seconds", type=float, default=20)
    ap.add_argument("--t1-concurrency", type=int, default=4)
    ap.add_argument("--t2-concurrency", type=int, default=120)
    a = ap.parse_args()
    alone, t1, t2 = asyncio.run(main_async(a))
    print("tier 1 alone:   ", alone)
    print("tier 1 overload:", t1)
    print("tier 2 overload:", t2)
    record("C05.2", f"triton_priority_{a.label.lower()}", {"priority_2_policy": a.label, "tier1_alone": alone,
                                                           "tier1": t1, "tier2": t2}, route="gpu")


if __name__ == "__main__":
    main()
