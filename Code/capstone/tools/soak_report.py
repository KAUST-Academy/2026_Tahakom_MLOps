#!/usr/bin/env python3
"""Reliability evidence for the capstone: a timed soak against the SLO, not a demo-window percentage.

    # CPU route: built-in open-loop load at the target rate; say what you did half way
    python capstone/tools/soak_report.py --url http://localhost:8080 --rps 50 --minutes 30 --record \
        --disruption "killed one of two local replicas at minute 15"   # or 'none'
    # cluster route: drive load with k6 (C10.1 k6/canary.js, 30 min), then read the same SLI from Prometheus
    python capstone/tools/soak_report.py --prometheus http://localhost:9090 --minutes 30 --record \
        --disruption "one replica deleted at minute 15"

Why not "99.5 % over the demo window": a 10-minute demo at 50 rps is 30,000
requests; 99.5 % allows 150 failures, and a window that short cannot show what
an SLO is about (sustained behaviour, budget consumption, alerting). So the
capstone separates three things and labels each honestly:

  slo        the objective, written down: 99.5 % of requests succeed in under
             300 ms over 28 days (error budget 0.5 % = about 3.6 hours of total
             outage, or 0.5 % of requests)
  soak       measured here: error ratio and p95 at the target rate for at least
             30 minutes, including a disruption (pod or node drain) half way,
             and the share of the 28-day error budget the soak would have consumed
             if it ran at this ratio all month
  alerting   demonstrated in C09.2: the multi-window burn-rate alert fires on an
             injected fault and clears after mitigation (evidence C09.2/incident)

The soak passes when the error ratio stays within the budget (<= 0.5 %), p95 is
within the latency objective and every request window of one minute keeps p95
under the objective (no hidden bad minute). 99.5 % over 28 days is a claim the
course cannot measure in a week: the evidence says "soak, 30 min", not "SLO met".
"""
from __future__ import annotations

import argparse
import asyncio
import json
import random
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
SLO = {"target": 0.995, "latency_ms": 300, "window_days": 28}


def pct(xs: list[float], p: float) -> float | None:
    xs = sorted(xs)
    return round(xs[min(len(xs) - 1, int(p * (len(xs) - 1)))], 1) if xs else None


async def soak(url: str, rps: float, seconds: float, texts: list[str]) -> list[tuple[float, int, float]]:
    """Open-loop: requests are sent on schedule whatever the server does (no coordinated omission)."""
    out: list[tuple[float, int, float]] = []
    async with httpx.AsyncClient(timeout=SLO["latency_ms"] / 1000 * 10) as c:
        async def one(t_sched: float, text: str):
            t0 = time.perf_counter()
            try:
                r = await c.post(url + "/v1/predict", json={"texts": [text]})
                code = r.status_code
            except httpx.HTTPError:
                code = 0
            out.append((t_sched, code, (time.perf_counter() - t0) * 1000))

        start, n, tasks = time.perf_counter(), int(seconds * rps), []
        for i in range(n):
            await asyncio.sleep(max(0.0, start + i / rps - time.perf_counter()))
            tasks.append(asyncio.create_task(one(i / rps, random.choice(texts))))
        await asyncio.gather(*tasks)
    return out


def summarize(rows: list[tuple[float, int, float]], minutes: float, disruption: str) -> dict:
    ok = [(t, ms) for t, code, ms in rows if code == 200]
    good = [ms for _, ms in ok if ms <= SLO["latency_ms"]]
    n = len(rows)
    err_ratio = 1 - len(good) / max(n, 1)                   # SLI: success AND under the latency objective
    per_min: dict[int, list[float]] = {}
    for t, ms in ok:
        per_min.setdefault(int(t // 60), []).append(ms)
    worst_min = max((pct(v, 0.95) for v in per_min.values()), default=None)
    budget = 1 - SLO["target"]
    res = {
        "slo": f"{SLO['target']:.1%} of requests succeed in under {SLO['latency_ms']} ms over {SLO['window_days']} days",
        "soak_minutes": round(minutes, 1), "requests": n, "rate_rps": round(n / max(minutes * 60, 1), 1),
        "error_ratio": round(err_ratio, 5), "availability_in_soak": round(1 - err_ratio, 5),
        "p95_ms": pct([ms for _, ms in ok], 0.95), "p99_ms": pct([ms for _, ms in ok], 0.99),
        "worst_minute_p95_ms": worst_min, "minutes_observed": len(per_min),
        "burn_rate": round(err_ratio / budget, 2),
        "budget_consumed_if_sustained_28d": f"{err_ratio / budget:.0%}",
        "disruption": disruption,
    }
    res["passed"] = bool(n) and err_ratio <= budget and (res["p95_ms"] or 1e9) <= SLO["latency_ms"] \
        and (worst_min or 1e9) <= SLO["latency_ms"] and minutes >= 30
    res["claim"] = ("soak evidence only: the 28-day SLO is an objective, not a measured result"
                    + ("" if minutes >= 30 else "; shorter than 30 minutes, does not count for the capstone"))
    return res


def from_prometheus(prom: str, minutes: float) -> tuple[dict, list[float]]:
    """Error ratio over the soak and per-minute p95 from the serving metrics (C09.1 names)."""
    end = time.time()
    start = end - minutes * 60
    rng = f"{int(minutes)}m"
    q_total = f"sum(increase(intent_request_seconds_count[{rng}]))"
    # good = 2xx answered within 300 ms; the histogram carries the status code, so nothing is counted twice
    q_bad = f'{q_total} - sum(increase(intent_request_seconds_bucket{{le="0.3",code=~"2.."}}[{rng}]))'
    q_p95 = "histogram_quantile(0.95, sum by (le) (rate(intent_request_seconds_bucket[1m])))"
    with httpx.Client(base_url=prom, timeout=30) as c:
        def scalar(q):
            r = c.get("/api/v1/query", params={"query": q, "time": end}).json()["data"]["result"]
            return float(r[0]["value"][1]) if r else 0.0
        total, bad = scalar(q_total), scalar(q_bad)
        series = c.get("/api/v1/query_range", params={"query": q_p95, "start": start, "end": end, "step": 60}).json()
    per_min = [float(v) * 1000 for s in series["data"]["result"] for _, v in s["values"] if v not in ("NaN", "+Inf")]
    return {"requests": int(total), "bad": int(bad)}, per_min


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:8080")
    ap.add_argument("--rps", type=float, default=50)
    ap.add_argument("--minutes", type=float, default=30)
    ap.add_argument("--prometheus", help="cluster route: read the SLI from Prometheus after a k6 soak")
    ap.add_argument("--disruption", default=None,
                    help="REQUIRED with --record: what you actually did during the soak (e.g. 'one replica deleted at "
                         "minute 15', 'node drain'); say 'none' if nothing")
    ap.add_argument("--record", action="store_true")
    a = ap.parse_args(argv)
    if a.record and not a.disruption:
        ap.error("--disruption is required with --record: state what you did half way, or 'none'")
    a.disruption = a.disruption or "not stated"
    if a.prometheus:
        counts, per_min = from_prometheus(a.prometheus, a.minutes)
        n, bad = counts["requests"], counts["bad"]
        rows = [(i * 60.0, 200, ms) for i, ms in enumerate(per_min)]       # one row per minute: its p95
        res = summarize(rows, a.minutes, a.disruption)
        err = bad / max(n, 1)
        res.update({"requests": n, "rate_rps": round(n / (a.minutes * 60), 1), "error_ratio": round(err, 5),
                    "availability_in_soak": round(1 - err, 5), "p95_ms": max(per_min) if per_min else None,
                    "p99_ms": None, "burn_rate": round(err / (1 - SLO["target"]), 2),
                    "budget_consumed_if_sustained_28d": f"{err / (1 - SLO['target']):.0%}", "source": "prometheus"})
        res["passed"] = n > 0 and err <= 1 - SLO["target"] and bool(per_min) and max(per_min) <= SLO["latency_ms"] \
            and a.minutes >= 30
        print(json.dumps(res, indent=2))
        print("SOAK", "PASS" if res["passed"] else "FAIL")
        if a.record:
            from mlopslab.evidence import record

            record("capstone", "soak", res, route="cluster")
        return 0 if res["passed"] else 1
    else:
        from mlopslab.data import load_split

        texts = load_split("test").text.tolist()
        rows = asyncio.run(soak(a.url, a.rps, a.minutes * 60, texts))
    res = summarize(rows, a.minutes, a.disruption)
    print(json.dumps(res, indent=2))
    print("SOAK", "PASS" if res["passed"] else "FAIL")
    if a.record:
        from mlopslab.evidence import record

        record("capstone", "soak", res)
    return 0 if res["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
