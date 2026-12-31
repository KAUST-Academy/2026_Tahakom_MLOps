#!/usr/bin/env python3
# Tahakom MLOps course v6.4
"""Open-loop step load (requests are sent on schedule, whether or not earlier ones returned).

    python tools/step_load.py --url http://localhost:8080 --steps 20:120 120:240 300:120 20:240 --out results/load.csv

Each step is RPS:SECONDS. Open loop is what real traffic does; a closed-loop
generator slows down when the service does and hides overload.
"""
import argparse
import asyncio
import csv
import random
import time
from pathlib import Path

import httpx

TEXTS = ["I lost my card", "my transfer of 300 SAR failed", "فقدت بطاقة مدى", "is there an outage in Jeddah",
         "I want a refund for 120 SAR", "how do I enable international roaming"]


async def main_async(a):
    rows = []
    async with httpx.AsyncClient(timeout=10, limits=httpx.Limits(max_connections=2000)) as c:
        async def fire(t_sched):
            t0 = time.perf_counter()
            try:
                r = await c.post(f"{a.url}/v1/predict", json={"texts": [random.choice(TEXTS)]})
                code = r.status_code
            except httpx.HTTPError:
                code = 0
            rows.append((round(t_sched, 3), code, round((time.perf_counter() - t0) * 1000, 2)))

        start, tasks = time.perf_counter(), []
        offset = 0.0
        for step in a.steps:
            rps, secs = map(float, step.split(":"))
            n = int(rps * secs)
            for i in range(n):
                t_sched = offset + i / rps
                delay = start + t_sched - time.perf_counter()
                if delay > 0:
                    await asyncio.sleep(delay)
                tasks.append(asyncio.create_task(fire(t_sched)))
            offset += secs
        await asyncio.gather(*tasks)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    with open(a.out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["t_sched_s", "status", "latency_ms"])
        w.writerows(sorted(rows))
    bad = sum(1 for r in rows if r[1] != 200)
    rate = 100 * bad / max(len(rows), 1)
    print(f"sent {len(rows)} requests; non-200: {bad} ({rate:.1f} % error rate)")
    if rate > 5:
        print("WARNING: more than 5 % of the requests failed: the trace is not valid. A kubectl port-forward cannot carry "
              "this load; run the generator in a pod (see the README).")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True)
    ap.add_argument("--steps", nargs="+", default=["20:120", "120:240", "300:120", "20:240"])
    ap.add_argument("--out", default="results/load.csv")
    asyncio.run(main_async(ap.parse_args()))
