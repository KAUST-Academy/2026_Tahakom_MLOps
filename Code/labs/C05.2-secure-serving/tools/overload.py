#!/usr/bin/env python3
# Tahakom MLOps course v6.6
"""Overload the gateway with tier-2 traffic while tier-1 keeps a small steady load.

    python tools/overload.py --gateway http://localhost:9000 --seconds 20 --t2-concurrency 120 --t1-concurrency 4

Records: tier-1 p99 and success rate during overload, how many tier-2 requests
were shed (503 + Retry-After) or rate-limited (429), and whether an allowed
request succeeds again after the burst (recovery).
"""
from __future__ import annotations

import argparse
import asyncio
import subprocess
import time
from collections import Counter
from pathlib import Path

import httpx

from mlopslab.evidence import record

TOOL = str(Path(__file__).with_name("issue_token.py"))


def token(*args):
    return subprocess.check_output(["python", TOOL, "token", *args], text=True).strip()


async def drive(client, url, tok, conc, stop, out: list):
    async def one():
        while time.perf_counter() < stop:
            t0 = time.perf_counter()
            try:
                r = await client.post(url, json={"texts": ["my transfer of 300 SAR failed"]},
                                      headers={"Authorization": f"Bearer {tok}"})
                code = r.status_code
            except httpx.HTTPError:
                code = 0
            out.append((code, (time.perf_counter() - t0) * 1000))
    await asyncio.gather(*[one() for _ in range(conc)])


def summary(rows):
    lat = sorted(ms for code, ms in rows if code == 200)
    codes = Counter(code for code, _ in rows)
    p = lambda q: round(lat[min(len(lat) - 1, int(q * len(lat)))], 2) if lat else None  # noqa: E731
    return {"requests": len(rows), "codes": dict(codes), "success_rate": round(codes[200] / max(len(rows), 1), 4),
            "p50_ms": p(0.5), "p99_ms": p(0.99)}


async def main_async(a):
    url = f"{a.gateway}/v1/models/icop-intent/predict"
    t1_tok = token("--tenant", "tenant-a", "--models", "icop-intent")
    t2_tok = token("--tenant", "tenant-b", "--models", "icop-intent", "icop-intent-canary")
    t1, t2 = [], []
    async with httpx.AsyncClient(timeout=5, limits=httpx.Limits(max_connections=a.t2_concurrency + a.t1_concurrency + 8)) as c:
        stop = time.perf_counter() + a.seconds
        await asyncio.gather(drive(c, url, t1_tok, a.t1_concurrency, stop, t1),
                             drive(c, url, t2_tok, a.t2_concurrency, stop, t2))
        await asyncio.sleep(2)
        rec = await c.post(url, json={"texts": ["I lost my card"]}, headers={"Authorization": f"Bearer {t2_tok}"})
    return summary(t1), summary(t2), rec.status_code


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--gateway", default="http://localhost:9000")
    ap.add_argument("--seconds", type=float, default=20)
    ap.add_argument("--t1-concurrency", type=int, default=4)
    ap.add_argument("--t2-concurrency", type=int, default=120)
    a = ap.parse_args()
    s1, s2, rec = asyncio.run(main_async(a))
    print("tier 1:", s1)
    print("tier 2:", s2)
    print("recovery request after burst:", rec)
    record("C05.2", "overload", {"policy": "priority admission: tier 2 shed above max_inflight - reserved_for_tier1",
                                 "tier1": s1, "tier2": s2, "accepted": s1["codes"].get(200, 0) + s2["codes"].get(200, 0),
                                 "rejected": {k: v for k, v in s2["codes"].items() if k != 200},
                                 "recovery_ok": rec == 200})


if __name__ == "__main__":
    main()
