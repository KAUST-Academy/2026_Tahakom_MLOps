#!/usr/bin/env python3
# Tahakom MLOps course v6.5
"""Run the canary analysis loop locally (CPU route): two real servers, weighted traffic, abort, rollback.

    python tools/canary_local.py --fault latency     # v2 sleeps 200 ms on 20 % of requests
    python tools/canary_local.py --fault wrong       # v2 is fast, error-free and wrong on 30 % of requests
    python tools/canary_local.py --fault wrong --golden
    python tools/canary_local.py --fault none        # clean promotion

Same steps and success conditions as rollouts/: 10 % -> 50 % -> 100 %, analysis
every interval at each step (error rate < 1 %, p95 < 150 ms, optional golden-set
accuracy >= 0.85), failureLimit 1. On abort, the canary weight returns to 0 and the
script measures how long until the stable version again serves 100 % of traffic
and passes its own health check.
"""
from __future__ import annotations

import argparse
from uuid import uuid4
from mlopslab.percentiles import nearest_rank
import asyncio
import os
import random
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx

from mlopslab.data import load_split
from mlopslab.evidence import record

ROOT = Path(__file__).resolve().parents[3]
MODEL = ROOT / "artifacts/candidates/baseline/model.onnx"
STEPS = [10, 50, 100]
FAULTS = {"none": {}, "latency": {"INJECT_LATENCY_MS": "200", "INJECT_LATENCY_FRACTION": "0.2"},
          "wrong": {"INJECT_WRONG_RATE": "0.3"}}


def port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def start(version: str, extra: dict) -> tuple[subprocess.Popen, str]:
    p = port()
    env = {**os.environ, "MODEL_PATH": str(MODEL), "MODEL_VERSION": version, **extra}
    proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "mlopslab.serve:app", "--port", str(p),
                             "--log-level", "warning"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{p}"
    for _ in range(80):
        try:
            if httpx.get(url + "/readyz", timeout=1).status_code == 200:
                return proc, url
        except httpx.HTTPError:
            time.sleep(0.25)
    raise RuntimeError("server did not start")


async def traffic(stable: str, canary: str, weight: int, seconds: float, rps: float, texts) -> dict:
    res = {"stable": [], "canary": []}
    async with httpx.AsyncClient(timeout=5) as c:
        async def one(target, url, text):
            t0 = time.perf_counter()
            try:
                r = await c.post(url + "/v1/predict", json={"texts": [text]})
                code = r.status_code
            except httpx.HTTPError:
                code = 0
            res[target].append((code, (time.perf_counter() - t0) * 1000))
        tasks, start_t, n = [], time.perf_counter(), int(seconds * rps)
        for i in range(n):
            await asyncio.sleep(max(0, start_t + i / rps - time.perf_counter()))
            target = "canary" if random.random() * 100 < weight else "stable"
            tasks.append(asyncio.create_task(one(target, canary if target == "canary" else stable, random.choice(texts))))
        await asyncio.gather(*tasks)
    out = {}
    for k, rows in res.items():
        lat = sorted(ms for code, ms in rows if code == 200)
        out[k] = {"n": len(rows), "error_rate": round(sum(code != 200 for code, _ in rows) / max(len(rows), 1), 4),
                  "p95_ms": nearest_rank(lat, .95)}
    return out


def golden(url: str) -> float:
    r = subprocess.run([sys.executable, "-m", "mlopslab.golden_probe", "--url", url + "/v1/predict", "--n", "300",
                        "--min-accuracy", "0.85"], capture_output=True, text=True)
    import json

    return json.loads(r.stdout.strip().splitlines()[-1])["accuracy"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fault", choices=list(FAULTS), default="latency")
    ap.add_argument("--golden", action="store_true", help="add the golden-set accuracy metric (Step 4)")
    ap.add_argument("--interval-s", type=float, default=8)
    ap.add_argument("--measurements", type=int, default=2)
    ap.add_argument("--rps", type=float, default=40)
    a = ap.parse_args()
    random.seed(0)
    texts = load_split("test", ROOT / "data/fixtures").text.tolist()
    stable_p, stable = start("1", {})
    canary_p, canary = start("2", FAULTS[a.fault])
    steps, aborted, failures = [], False, 0
    try:
        for w in STEPS:
            for m in range(a.measurements):
                t = asyncio.run(traffic(stable, canary, w, a.interval_s, a.rps, texts))
                c = t["canary"]
                checks = {"error-rate": c["error_rate"] < 0.01,
                          "p95-latency-ms": c["p95_ms"] is not None and c["p95_ms"] < 150}
                if a.golden:
                    acc = golden(canary)
                    checks["golden-set-accuracy"] = acc >= 0.85
                    c["golden_accuracy"] = acc
                ok = all(checks.values())
                failures += not ok
                steps.append({"weight": w, "measurement": m + 1, "canary": c, "stable": t["stable"], "checks": checks,
                              "result": "Successful" if ok else "Failed"})
                print(f"weight {w:3d}% #{m + 1}: canary p95 {c['p95_ms']} ms, errors {c['error_rate']}"
                      + (f", golden acc {c.get('golden_accuracy')}" if a.golden else "") + f" -> {'ok' if ok else 'FAIL'}")
                if failures > 1:                     # failureLimit: 1
                    aborted = True
                    break
            if aborted:
                break
        t0 = time.perf_counter()
        if aborted:
            # rollback: weight 0, then verify stable serves all traffic and is healthy
            post = asyncio.run(traffic(stable, canary, 0, 3, a.rps, texts))
            healthy = httpx.get(stable + "/readyz").status_code == 200 and post["stable"]["error_rate"] < 0.01
            rollback_s = round(time.perf_counter() - t0, 2)
            print(f"RolloutAborted: canary weight -> 0; stable verified healthy={healthy} in {rollback_s} s")
        else:
            rollback_s, healthy = None, True
            print("canary promoted to 100 %")
        context = {"run_id": uuid4().hex, "revision": "local-v2",
                   "tuple": f"icop-intent/2 {a.fault} golden={a.golden}"}
        record("C10.1", "canary", {**context, "fault": a.fault, "golden_metric": a.golden, "steps": steps,
                                   "analysis": {"interval_s": a.interval_s, "failure_limit": 1,
                                                "conditions": ["error_rate < 0.01", "p95_ms < 150"]
                                                + (["golden_accuracy >= 0.85"] if a.golden else [])},
                                   "aborted": aborted, "rollback_seconds": rollback_s, "stable_healthy_after": healthy},
               route="cpu")
        record("C10.1", "release_tuple", {**context, "image": "local:mlopslab.serve", "model": "icop-intent/2 (candidate)",
                                          "config": FAULTS[a.fault] or "default", "features": "schema-v1",
                                          "stable": "icop-intent/1", "evidence_label": "demonstrated"}, route="cpu")
    finally:
        for p in (stable_p, canary_p):
            p.terminate()


if __name__ == "__main__":
    main()
