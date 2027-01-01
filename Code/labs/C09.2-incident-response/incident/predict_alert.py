#!/usr/bin/env python3
# Tahakom MLOps course v6.6
"""Predict, before injecting a failure, whether and when each SLO alert will fire.

    python incident/predict_alert.py --error-rate 0.10 --duration-min 20
    python incident/predict_alert.py --error-rate 0.02 --duration-min 120

Simulates the recorded error-ratio windows (5m, 30m, 1h, 6h) minute by minute
for a step failure starting at t=0 on top of a clean history, and reports the
first minute each multiwindow rule is true. Compare with what Alertmanager
actually does (scrape and evaluation intervals add up to ~1 minute).
"""
import argparse
import json

SLO_BUDGET = 0.005
RULES = {"page (14.4x, 1h & 5m)": (14.4, 60, 5), "ticket (6x, 6h & 30m)": (6.0, 360, 30)}


def window_ratio(series: list[float], t: int, w: int) -> float:
    lo = max(0, t - w + 1)
    pts = series[lo:t + 1]
    pad = w - len(pts)                      # minutes before t=0 were clean
    return sum(pts) / (len(pts) + pad)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--error-rate", type=float, required=True, help="fraction of requests failing during the fault")
    ap.add_argument("--duration-min", type=int, required=True)
    ap.add_argument("--horizon-min", type=int, default=240)
    a = ap.parse_args()
    series = [a.error_rate if t < a.duration_min else 0.0 for t in range(a.horizon_min)]
    out = {"error_rate": a.error_rate, "duration_min": a.duration_min,
           "burn_rate_during_fault": round(a.error_rate / SLO_BUDGET, 1),
           "budget_consumed_pct_of_28d": round(100 * a.error_rate * a.duration_min / (SLO_BUDGET * 28 * 24 * 60), 2)}
    for name, (burn, long_w, short_w) in RULES.items():
        thr = burn * SLO_BUDGET
        fire = next((t for t in range(a.horizon_min) if window_ratio(series, t, long_w) > thr
                     and window_ratio(series, t, short_w) > thr), None)
        clear = None
        if fire is not None:
            clear = next((t for t in range(fire, a.horizon_min) if not (window_ratio(series, t, long_w) > thr
                                                                        and window_ratio(series, t, short_w) > thr)), None)
        out[name] = {"fires_at_min": fire, "clears_at_min": clear}
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
