#!/usr/bin/env python3
# Tahakom MLOps course v6.6
"""Reliability evidence for the capstone: a timed soak against the SLO, not a demo-window percentage.

    # CPU route: built-in open-loop load at the target rate; say what you did half way
    python capstone/tools/soak_report.py --url http://localhost:8080 --rps 50 --minutes 30 --record \
        --disruption none  # baseline
    # cluster route: drive load with k6 (C10.1 k6/canary.js, 30 min), then read the same SLI from Prometheus
    python capstone/tools/soak_report.py --prometheus http://localhost:9090 --minutes 30 --record \
        --disruption replica-deleted --event event.json

Why not "99.5 % over the demo window": a 10-minute demo at 50 rps is 30,000
requests; 99.5 % allows 150 failures, and a window that short cannot show what
an SLO is about (sustained behaviour, budget consumption, alerting). So the
capstone separates three things and labels each honestly:

  slo        the objective, written down: 99.5 % of requests succeed in under
             300 ms over 28 days (error budget 0.5 % = about 3.36 hours of total
             outage, or 0.5 % of requests)
  soak       measured here: error ratio and p95 at the target rate for at least
             30 minutes, including a disruption (pod or node drain) half way,
             and the share of the 28-day error budget the soak would have consumed
             if it ran at this ratio all month
  alerting   demonstrated in C09.2: the multi-window burn-rate alert fires on an
             injected fault and clears after mitigation (evidence C09.2/incident)

The performance check passes when the error ratio stays within the budget (<= 0.5 %), p95 is
within the latency objective and every request window of one minute keeps p95
under the objective (no hidden bad minute). 99.5 % over 28 days is a claim the
course cannot measure in a week: the evidence says "soak, 30 min", not "SLO met".
"""
from __future__ import annotations

import argparse
from mlopslab.percentiles import nearest_rank
import asyncio
import json
import math
from collections import Counter
import random
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
SLO = {"target": 0.995, "latency_ms": 300, "window_days": 28}


def pct(xs: list[float], p: float) -> float | None:
    return nearest_rank(xs, p)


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
            out.append((t0 - start, code, (time.perf_counter() - start - t_sched) * 1000))

        start, n, tasks = time.perf_counter(), int(seconds * rps), []
        for i in range(n):
            await asyncio.sleep(max(0.0, start + i / rps - time.perf_counter()))
            tasks.append(asyncio.create_task(one(i / rps, random.choice(texts))))
        await asyncio.gather(*tasks)
    return out


def summarize(rows: list[tuple[float, int, float]], minutes: float, disruption: str, rps=50) -> dict:
    ok = [(t, ms) for t, code, ms in rows if 200 <= code < 300]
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
    counts = Counter(int(t // 60) for t, _, _ in rows)
    res["target_rps"] = rps
    res["coverage_ok"] = coverage(counts, per_min, minutes, rps)
    res["performance_passed"] = (res["coverage_ok"] and err_ratio <= budget + 1e-12
                     and res["p95_ms"] <= SLO["latency_ms"] and worst_min <= SLO["latency_ms"])
    res["claim"] = ("soak evidence only: the 28-day SLO is an objective, not a measured result"
                    + ("" if minutes >= 30 else "; shorter than 30 minutes, does not count for the capstone"))
    return assess(res)


def coverage(counts, latencies, minutes, rps):
    if not (minutes >= 30 and float(minutes).is_integer() and math.isfinite(rps) and rps >= 50):
        return False
    expected = set(range(int(minutes)))
    return (set(counts) == set(latencies) == expected and min(counts.values()) >= .95 * 60 * rps
            and sum(counts.values()) >= .99 * minutes * 60 * rps)


def from_prometheus(prom, minutes, disruption="not stated", rps=50):
    end = int(time.time())
    start = end - int(minutes)*60
    window = f"{int(minutes)}m"
    total_q = "sum(increase(intent_request_seconds_count[{}]))"
    p95_q = 'histogram_quantile(0.95, sum by (le) (rate(intent_request_seconds_bucket{{code=~"2.."}}[{}])))'
    good_q = 'sum(increase(intent_request_seconds_bucket{{le="0.3",code=~"2.."}}[{}]))'
    with httpx.Client(base_url=prom, timeout=30) as c:
        def query(endpoint, **params):
            result = c.get("/api/v1/"+endpoint, params=params).raise_for_status().json()
            if result.get("status") != "success" or result.get("warnings"):
                raise ValueError("Incomplete Prometheus response")
            series, = result["data"]["result"]
            return series

        def number(value):
            x = float(value)
            if not math.isfinite(x) or x < 0:
                raise ValueError("Invalid sample")
            return x

        def scalar(q):
            return number(query("query", query=q.format(window), time=end)["value"][1])

        def series(q):
            rows = query("query_range", query=q.format("1m"), start=start+60, end=end, step=60)["values"]
            out = {}
            for ts, value in rows:
                index = (float(ts)-start)/60-1
                if not index.is_integer() or index in out:
                    raise ValueError("Misaligned minute")
                out[int(index)] = number(value)
            return out

        total, good, p95 = scalar(total_q), scalar(good_q), scalar(p95_q)*1000
        counts, latencies, good_minutes = series(total_q), series(p95_q), series(good_q)
    complete = (coverage(counts, latencies, minutes, rps) and set(good_minutes) == set(counts)
                and all(good_minutes[i] <= counts[i]+1e-6 for i in counts)
                and good <= total+1e-6 and total >= .99 * minutes*60*rps)
    error = max(0, 1-good/total) if total else 1
    worst = max(latencies.values(), default=0)*1000
    burn = error/(1-SLO["target"])
    return assess(dict(source="prometheus", requests=round(total), soak_minutes=minutes, target_rps=rps,
                rate_rps=round(total/(minutes*60), 2), availability_in_soak=round(1-error, 5),
                error_ratio=round(error, 5), p95_ms=p95, p99_ms=None, worst_minute_p95_ms=worst,
                minutes_observed=len(latencies), coverage_ok=complete, disruption=disruption,
                burn_rate=round(burn, 2), budget_consumed_if_sustained_28d=f"{burn:.0%}",
                slo="99.5% successful within 300 ms over 28 days", claim="Soak evidence only",
                performance_passed=complete and burn <= 1+1e-9 and max(p95, worst) <= SLO["latency_ms"], window_end=end))


def assess(res, event=None):
    """A measurement alone cannot certify recovery or the entire capstone."""
    event = event or {}
    end = res.get("window_end", 0)
    duration = res["soak_minutes"]*60
    deleted, recovered = event.get("deleted_at"), event.get("recovered_at")
    valid = (res["disruption"] == "replica-deleted" and end > 0
             and all(type(x) in (float, int) and math.isfinite(x) for x in (deleted, recovered))
             and abs(deleted - (end-duration/2)) <= 60 and deleted < recovered <= end
             and all(isinstance(event.get(k), str) and event[k].strip()
                     for k in ("deleted_uid", "replacement_uid", "evidence_ref"))
             and event["deleted_uid"] != event["replacement_uid"])
    res["event_valid"] = valid
    res["resilience_passed"] = res["passed"] = bool(res["performance_passed"] and valid)
    res["acceptance"] = "pending evidence review" if res["passed"] else "incomplete"
    if event:
        res["event"] = event
    return res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:8080")
    ap.add_argument("--rps", type=float, default=50)
    ap.add_argument("--minutes", type=float, default=30)
    ap.add_argument("--prometheus", help="cluster route: read the SLI from Prometheus after a k6 soak")
    ap.add_argument("--disruption", default=None,
                    help="REQUIRED with --record: what you actually did during the soak (e.g. 'one replica deleted at "
                         "minute 15', 'node drain'); say 'none' if nothing")
    ap.add_argument("--event", type=Path, help="Deletion and recovery JSON captured during this run")
    ap.add_argument("--record", action="store_true")
    a = ap.parse_args(argv)
    if a.record and not a.disruption:
        ap.error("--disruption is required with --record: state what you did half way, or 'none'")
    a.disruption = a.disruption or "not stated"
    if not (math.isfinite(a.rps) and a.rps > 0 and math.isfinite(a.minutes) and a.minutes > 0):
        ap.error("Use positive, finite duration and request rate.")
    if a.prometheus:
        if not float(a.minutes).is_integer():
            ap.error("Prometheus needs whole minutes.")
        try:
            res = from_prometheus(a.prometheus, a.minutes, a.disruption, a.rps)
        except (ValueError, KeyError, IndexError, TypeError, httpx.HTTPError) as exc:
            res = dict(performance_passed=False, coverage_ok=False, source="prometheus", reason=str(exc),
                       soak_minutes=a.minutes, disruption=a.disruption)
    else:
        from mlopslab.data import load_split
        texts = load_split("test").text.tolist()
        start = time.time()
        rows = asyncio.run(soak(a.url, a.rps, a.minutes * 60, texts))
        res = summarize(rows, a.minutes, a.disruption, a.rps)
        res["window_end"] = start + a.minutes*60
    try:
        event = json.loads(a.event.read_text()) if a.event else {}
        if not isinstance(event, dict):
            raise ValueError("Expected an event object")
    except (ValueError, OSError) as exc:
        event = {}
        res["event_error"] = str(exc)
    assess(res, event)
    baseline = a.disruption == "none" and not a.event
    print(json.dumps(res, indent=2))
    print("Performance", res["performance_passed"], "Resilience", res["resilience_passed"])
    if a.record:
        from mlopslab.evidence import record
        record("capstone", "soak_baseline" if baseline else "soak", res,
               route="cluster" if a.prometheus else None)
    return 0 if (res["performance_passed"] if baseline else res["passed"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
