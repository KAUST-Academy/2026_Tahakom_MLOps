#!/usr/bin/env python3
# Tahakom MLOps course v6.5
"""Send traced requests through the gateway: normal ones, one with PII, one that fails.

    python tools/trace_demo.py --gateway http://localhost:9000 --token "$(python ../C05.2-secure-serving/tools/issue_token.py token --tenant tenant-a --models icop-intent)"

Prints the trace ids so you can find them in Tempo/Jaeger and in the logs, and two
`export SLOW_TRACE=...` / `export PII_TRACE=...` lines: `eval "$(... | grep '^export')"`.
Start the model server with INJECT_LATENCY_MS=300 INJECT_LATENCY_FRACTION=0.3 to
create slow requests worth explaining.
"""
import argparse
import secrets

import httpx


def traceparent() -> tuple[str, str]:
    tid = secrets.token_hex(16)
    return tid, f"00-{tid}-{secrets.token_hex(8)}-01"


ap = argparse.ArgumentParser()
ap.add_argument("--gateway", default="http://localhost:9000")
ap.add_argument("--token", required=True)
ap.add_argument("--n", type=int, default=30)
a = ap.parse_args()
cases = [("normal", "I lost my card")] * a.n + [("pii", "my iqama is 2123456789, call 0551234567"),
                                                ("failure", "x" * 900)]
slowest = None
pii_tid = None
with httpx.Client(timeout=10) as c:
    for kind, text in cases:
        tid, tp = traceparent()
        r = c.post(f"{a.gateway}/v1/models/icop-intent/predict", json={"texts": [text]},
                   headers={"Authorization": f"Bearer {a.token}", "traceparent": tp})
        ms = r.elapsed.total_seconds() * 1000
        if kind == "normal" and (slowest is None or ms > slowest[1]):
            slowest = (tid, ms)
        if kind == "pii":
            pii_tid = tid
        if kind != "normal":
            print(f"{kind:8} status {r.status_code}  trace_id {tid}")
print(f"slowest  {slowest[1]:.0f} ms  trace_id {slowest[0]}")
print(f"export SLOW_TRACE={slowest[0]}")
print(f"export PII_TRACE={pii_tid}")
