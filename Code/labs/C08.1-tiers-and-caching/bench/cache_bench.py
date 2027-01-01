#!/usr/bin/env python3
# Tahakom MLOps course v6.5
"""Measure the tiers: cache benefit, version invalidation, failure isolation.

    python bench/cache_bench.py contracts
    python bench/cache_bench.py cache    --cached http://localhost:9300 --uncached http://localhost:9310
    python bench/cache_bench.py version  --ingress http://localhost:9300 --predictor http://localhost:8080
    python bench/cache_bench.py failure  --ingress http://localhost:9300 --replaced-by triton
    python bench/cache_bench.py failure  --ingress http://localhost:9300 --not-run "no Triton image on this laptop"

Workload: Zipf-distributed repeats over the test-set messages (a few questions
are very common, most are rare), which is what support traffic looks like.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import time
from pathlib import Path

import httpx
import numpy as np

from mlopslab.data import file_digest, load_split
from mlopslab.evidence import record

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parents[1]


def workload(n: int, s: float = 1.1, seed: int = 0) -> list[str]:
    texts = load_split("test", ROOT / "data/fixtures").text.drop_duplicates().tolist()
    rng = np.random.default_rng(seed)
    ranks = rng.zipf(s, size=n * 3)
    ranks = ranks[ranks <= len(texts)][:n]
    return [texts[r - 1] for r in ranks]


async def drive(url: str, texts: list[str], conc: int = 16) -> list[dict]:
    out, it = [], iter(texts)

    async def worker(c):
        for t in it:
            t0 = time.perf_counter()
            try:
                r = await c.post(f"{url}/v1/intent", json={"texts": [t]})
                try:
                    body = r.json()
                except ValueError:                         # e.g. a plain-text 500: count the status, do not crash
                    body = {}
                out.append({"status": r.status_code, "ms": (time.perf_counter() - t0) * 1000,
                            "cache": body.get("cache"), "version": body.get("model_version")})
            except httpx.HTTPError:
                out.append({"status": 0, "ms": (time.perf_counter() - t0) * 1000, "cache": None, "version": None})

    async with httpx.AsyncClient(timeout=5) as c:
        await asyncio.gather(*[worker(c) for _ in range(conc)])
    return out


def q(xs, p):
    xs = sorted(xs)
    return round(xs[min(len(xs) - 1, int(p * len(xs)))], 2) if xs else None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("phase", choices=["contracts", "cache", "version", "failure"])
    ap.add_argument("--cached", default="http://localhost:9300")
    ap.add_argument("--uncached", default="http://localhost:9310")
    ap.add_argument("--ingress", default="http://localhost:9300")
    ap.add_argument("--predictor", default="http://localhost:8080")
    ap.add_argument("--requests", type=int, default=3000)
    ap.add_argument("--replaced-by", default="")
    ap.add_argument("--not-run", default="", metavar="REASON",
                    help="Step 5 was skipped (e.g. no Triton image on a laptop): record that, with the reason")
    a = ap.parse_args()

    if a.phase == "contracts":
        files = sorted((HERE / "contracts").glob("*.json"))
        record("C08.1", "tier_contracts", {"tiers": [
            {"tier": "ingress", "contract_in": "ingress_request.schema.json", "owns": "validation, cache, deadline, breaker"},
            {"tier": "prediction", "contract_out": "prediction.schema.json", "owns": "model execution, batching"},
            {"tier": "results", "contract_in": "result_record.schema.json", "owns": "durable idempotent storage"}],
            "schemas": {f.name: file_digest(f) for f in files}})
        print("recorded tier contracts")
        return

    if a.phase == "cache":
        wl = workload(a.requests)
        res = {}
        for name, url in [("uncached", a.uncached), ("cached", a.cached)]:
            before = httpx.get(f"{url}/stats").json()
            rows = asyncio.run(drive(url, wl))
            after = httpx.get(f"{url}/stats").json()
            ok = [r["ms"] for r in rows if r["status"] == 200]
            delta = {k: after[k] - before[k] for k in ("hits", "misses", "upstream_calls")}
            delta["hit_rate"] = round(delta["hits"] / max(1, delta["hits"] + delta["misses"]), 4)
            res[name] = {"p50_ms": q(ok, 0.5), "p95_ms": q(ok, 0.95), "ok": len(ok), "requests": len(rows),
                         "stats": delta}
            print(f"{name:9} p50 {res[name]['p50_ms']} ms  p95 {res[name]['p95_ms']} ms  "
                  f"hit rate {res[name]['stats']['hit_rate']}  upstream calls {res[name]['stats']['upstream_calls']}")
        record("C08.1", "cache_benchmark", {
            "workload": {"requests": a.requests, "distribution": "zipf s=1.1 over unique test messages",
                         "unique_texts": len(set(wl))},
            "hit_rate": res["cached"]["stats"]["hit_rate"], "p50_ms_cached": res["cached"]["p50_ms"],
            "p50_ms_uncached": res["uncached"]["p50_ms"], "p95_ms_cached": res["cached"]["p95_ms"],
            "p95_ms_uncached": res["uncached"]["p95_ms"],
            "upstream_calls_saved": res["uncached"]["stats"]["upstream_calls"] - res["cached"]["stats"]["upstream_calls"],
            "invalidation_ok": "see version phase"}, )
        return

    if a.phase == "version":
        served = httpx.get(f"{a.predictor}/readyz").json()["model_version"]
        time.sleep(2.5)                        # ingress refreshes its view of the version every 2 s
        rows = asyncio.run(drive(a.ingress, workload(800, seed=1)))
        versions = {r["version"] for r in rows if r["status"] == 200}
        first = [r["cache"] for r in rows[:100]]
        ok = versions == {served}
        print(f"predictor serves v{served}; responses carried versions {versions}; "
              f"misses in the first 100 after the switch: {first.count('miss')}")
        from mlopslab.evidence import EVIDENCE_DIR

        p = EVIDENCE_DIR / "C08.1" / "cache_benchmark.json"
        doc = json.loads(p.read_text())["data"] if p.exists() else {}
        doc.update({"invalidation_ok": ok, "after_version_switch": {"served_version": served,
                    "response_versions": sorted(v for v in versions if v), "misses_first_100": first.count("miss")}})
        record("C08.1", "cache_benchmark", doc)
        return

    if a.phase == "failure":
        print("stop the prediction tier now (Ctrl-C it or scale it to 0); measuring for 20 s ...")
        t_end = time.time() + 20
        rows = []
        while time.time() < t_end:
            rows += asyncio.run(drive(a.ingress, workload(50, seed=int(time.time()))))
        codes = {}
        for r in rows:
            codes[r["status"]] = codes.get(r["status"], 0) + 1
        fail_ms = [r["ms"] for r in rows if r["status"] == 503]
        st = httpx.get(f"{a.ingress}/stats").json()
        obs = {"codes": codes, "p95_ms_of_503": q(fail_ms, 0.95), "breaker_rejections": st["breaker_rejections"],
               "retries": st["retries"], "served_from_cache_while_down": st.get("degraded_served", 0)}
        print(json.dumps(obs, indent=2))
        if a.replaced_by:
            rep = {"replaced": a.replaced_by}
        elif a.not_run:
            rep = {"replaced": f"not run: {a.not_run}", "evidence_label": "not-run"}
        else:   # Step 4 on its own: the record stays incomplete until Step 5 runs or is declared skipped
            rep = {"replaced": None, "evidence_label": "not-run"}
            print("note: tier_replacement is incomplete until Step 5 (--replaced-by) or --not-run REASON")
        record("C08.1", "tier_replacement", {**rep, "failure_observation": obs})


if __name__ == "__main__":
    main()
