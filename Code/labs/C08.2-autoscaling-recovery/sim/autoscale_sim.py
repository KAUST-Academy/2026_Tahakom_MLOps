#!/usr/bin/env python3
# Tahakom MLOps course v6.7
"""Discrete-time simulation of a model service under an autoscaler, including a metrics outage.

    python sim/autoscale_sim.py --policy fallback --out results/sim_fallback.csv
    python sim/autoscale_sim.py --compare            # freeze vs fallback vs missing-as-zero, one table + plot

Model (1 s steps): arrivals follow a daily-shaped demand with a burst; each
replica serves `mu` requests/s; work beyond capacity queues; new replicas
become ready after `startup_s`. The autoscaler keeps utilization at
`target_util` from the measured request rate (the lab KEDA trigger uses in-flight HTTP requests), scales up
immediately, removes one replica after each new 300 s interval
of sustained lower demand. Between `outage_start` and `outage_end` the metric is
unavailable and the policy decides:
  freeze           keep the current replica count (HPA behaviour when metrics are missing)
  fallback         go to a declared safe count, never below current (KEDA fallback)
  missing_as_zero  treat the gap as zero load (a common bug in custom scalers)
Latency is estimated with Little's law: queue / service rate + service time.
"""
from __future__ import annotations

import argparse
import csv
import math
from pathlib import Path


def demand(t: int) -> float:
    base = 120 + 80 * math.sin(2 * math.pi * t / 1800)          # 30-minute "day"
    burst = 260 if 900 <= t < 1100 else 0                         # campaign burst
    return max(10.0, base + burst)


def simulate(policy: str, seconds: int = 1800, mu: float = 40.0, target_util: float = 0.7, rmin: int = 2,
             rmax: int = 10, startup_s: int = 45, outage: tuple[int, int] = (850, 1400), safe: int = 10,
             slo_ms: float = 250.0) -> tuple[list[dict], dict]:
    if not rmin <= safe <= rmax:
        raise ValueError("safe must be between rmin and rmax")
    replicas, ready_at, queue = rmin, [], 0.0
    last_scale_up, below_since = -999, None
    rows, violations, replica_seconds, served, dropped = [], 0, 0, 0.0, 0.0
    for t in range(seconds):
        ready = replicas - sum(1 for x in ready_at if x > t)
        lam = demand(t)
        cap = ready * mu
        queue += lam
        done = min(queue, cap)
        queue -= done
        served += done
        if queue > 30 * cap:                     # clients time out and give up
            dropped += queue - 30 * cap
            queue = 30 * cap
        latency_ms = (queue / max(cap, 1e-9) + 1 / mu) * 1000
        metric_ok = not (outage[0] <= t < outage[1])
        desired = replicas
        if metric_ok:   # simulation input: arrival rate (requests/s)
            desired = min(rmax, max(rmin, math.ceil(lam / (mu * target_util))))
        elif policy == "fallback":
            desired = max(replicas, safe)
        elif policy == "missing_as_zero":
            desired = rmin
        # freeze: desired = replicas
        if desired > replicas:
            ready_at += [t + startup_s] * (desired - replicas)
            replicas, last_scale_up, below_since = desired, t, None
        elif desired < replicas:
            below_since = below_since if below_since is not None else t
            if t - below_since >= 300 and t - last_scale_up >= 60:
                replicas -= 1
                ready_at = ready_at[:-1] if ready_at else ready_at
                below_since = t
        else:
            below_since = None
        violations += latency_ms > slo_ms
        replica_seconds += replicas
        rows.append({"t": t, "demand_rps": round(lam, 1), "replicas": replicas, "ready": ready,
                     "queue": round(queue, 1), "latency_ms": round(latency_ms, 1), "metric_ok": int(metric_ok)})
    summary = {"policy": policy, "slo_violation_seconds": violations, "replica_minutes": round(replica_seconds / 60, 1),
               "requests_dropped": int(dropped), "max_latency_ms": max(r["latency_ms"] for r in rows),
               "outage_window_s": list(outage), "safe_replicas": safe}
    return rows, summary


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--policy", choices=["freeze", "fallback", "missing_as_zero"], default="fallback")
    ap.add_argument("--compare", action="store_true")
    ap.add_argument("--out", default="results/sim.csv")
    ap.add_argument("--safe", type=int, default=10,
                    help="replicas the fallback holds (default 10 = maxReplicaCount; keda/scaledobject-intent.yaml declares 6)")
    ap.add_argument("--startup-s", type=int, default=45, help="seconds until a new replica is ready")
    a = ap.parse_args()
    policies = ["freeze", "fallback", "missing_as_zero"] if a.compare else [a.policy]
    out = Path(a.out).parent
    out.mkdir(parents=True, exist_ok=True)
    results = {}
    for p in policies:
        rows, s = simulate(p, safe=a.safe, startup_s=a.startup_s)
        results[p] = (rows, s)
        with open(out / f"sim_{p}.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        print(f"{p:16} SLO-violation s {s['slo_violation_seconds']:5d}  replica-min {s['replica_minutes']:7.1f}  "
              f"dropped {s['requests_dropped']:7d}  max latency {s['max_latency_ms']:9.0f} ms")
    if a.compare:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        fig, ax = plt.subplots(2, 1, figsize=(8, 5), sharex=True)
        for p, (rows, _) in results.items():
            ax[0].plot([r["t"] for r in rows], [r["replicas"] for r in rows], label=p)
            ax[1].plot([r["t"] for r in rows], [min(r["latency_ms"], 5000) for r in rows], label=p)
        for x in ax:
            x.axvspan(850, 1400, color="grey", alpha=0.15)
        ax[0].set_ylabel("replicas")
        ax[1].set_ylabel("latency ms (capped)")
        ax[1].set_xlabel("seconds (grey: metrics unavailable)")
        ax[0].legend(fontsize=8)
        fig.tight_layout()
        fig.savefig(out / "sim_compare.png", dpi=120)
        from mlopslab.evidence import record

        record("C08.2", "missing_metric", {"evidence_label": "analyzed", "behavior": {p: s for p, (_, s) in results.items()},
                                          "recovered": True, "method": "sim/autoscale_sim.py --compare",
                                          "safe_replicas": a.safe, "startup_s": a.startup_s}, route="cpu")


if __name__ == "__main__":
    main()
