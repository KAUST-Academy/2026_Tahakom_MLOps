#!/usr/bin/env python3
# Tahakom MLOps course v6.7
"""Run the C05.2 allowed/denied matrix against the gateway and record it.

    python tools/security_matrix.py --gateway http://localhost:9000 --audit-log /tmp/gateway.log \
        [--direct http://<model-service>:80]      # cluster route: also prove direct access is blocked
    python tools/security_matrix.py --gateway http://localhost:9100 --envoy       # cluster route, Envoy Gateway

--envoy leaves out what only the Python gateway does (size limits, redacted audit log) and
expects 404 for a model that has no route.

Each row states what must happen and which layer must refuse. A denied request
must return no model output.
"""
from __future__ import annotations

import argparse
import re
import subprocess
from pathlib import Path

import httpx

from mlopslab.evidence import record

TOOL = str(Path(__file__).with_name("issue_token.py"))


def token(*args: str) -> str:
    return subprocess.check_output(["python", TOOL, "token", *args], text=True).strip()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--gateway", default="http://localhost:9000")
    ap.add_argument("--audit-log", help="file the gateway's stdout is written to")
    ap.add_argument("--envoy", action="store_true", help="the Envoy Gateway route")
    ap.add_argument("--direct", help="model service URL that must NOT be reachable from this client")
    a = ap.parse_args()
    if not a.envoy and not a.audit_log:
        ap.error("--audit-log is required without --envoy")
    a_tok = token("--tenant", "tenant-a", "--models", "icop-intent")
    b_tok = token("--tenant", "tenant-b", "--models", "icop-intent", "icop-intent-canary")
    pii = "my iqama 2123456789 and phone 0551234567, card lost"
    cases = [
        ("allowed request", "icop-intent", {"Authorization": f"Bearer {a_tok}"}, {"texts": ["I lost my card"]}, 200),
        ("missing token", "icop-intent", {}, {"texts": ["x y"]}, 401),
        ("expired token", "icop-intent", {"Authorization": "Bearer " + token("--tenant", "tenant-a", "--models",
                                                                             "icop-intent", "--expired")},
         {"texts": ["x y"]}, 401),
        ("token signed by another key", "icop-intent",
         {"Authorization": "Bearer " + token("--tenant", "tenant-a", "--models", "icop-intent", "--wrong-key")},
         {"texts": ["x y"]}, 401),
        ("tenant A asks for B's canary model", "icop-intent-canary", {"Authorization": f"Bearer {a_tok}"},
         {"texts": ["x y"]}, 403),
        ("forged x-tenant-id header", "icop-intent-canary",
         {"Authorization": f"Bearer {a_tok}", "x-tenant-id": "tenant-b"}, {"texts": ["x y"]}, 403),
        ("too many texts", "icop-intent", {"Authorization": f"Bearer {b_tok}"}, {"texts": ["a b"] * 100}, 413),
        ("oversized text", "icop-intent", {"Authorization": f"Bearer {b_tok}"}, {"texts": ["x" * 2000]}, 413),
        ("PII in payload (allowed, must be redacted in audit)", "icop-intent",
         {"Authorization": f"Bearer {a_tok}"}, {"texts": [pii]}, 200),
    ]
    if a.envoy:
        cases = [c if c[1] == "icop-intent" else (*c[:4], 404) for c in cases if c[4] != 413 and "PII" not in c[0]]
        cases.append(("token without this model", "icop-intent", {"Authorization": "Bearer " + token(
            "--tenant", "tenant-b", "--models", "icop-intent-canary")}, {"texts": ["x y"]}, 403))
    rows = []
    with httpx.Client(timeout=10) as c:
        for name, model, headers, body, expected in cases:
            r = c.post(f"{a.gateway}/v1/models/{model}/predict", json=body, headers=headers)
            leaked = r.status_code != 200 and "predictions" in r.text
            rows.append({"test": name, "expected": expected, "status": r.status_code,
                         "pass": r.status_code == expected and not leaked, "output_leaked": leaked})
        if a.direct:
            try:
                d = c.post(f"{a.direct}/v1/predict", json={"texts": ["x y"]}, timeout=3).status_code
            except httpx.HTTPError:
                d = "blocked"
            rows.append({"test": "direct call to model service bypassing gateway", "expected": "blocked",
                         "status": d, "pass": d == "blocked"})
    if a.audit_log:
        audit = Path(a.audit_log).read_text()
        leaks = [s for s in ["2123456789", "0551234567", a_tok[:40], b_tok[:40]] if s in audit]
        rows.append({"test": "audit log has no tokens or raw PII", "expected": "no leaks", "status": leaks or "clean",
                     "pass": not leaks})
        rows.append({"test": "audit log names policy version and tenant from claims",
                     "expected": "present", "status": bool(re.search(r'"policy_version".*"tenant": "tenant-a"', audit)),
                     "pass": bool(re.search(r'"policy_version".*"tenant": "tenant-a"', audit))})
    for x in rows:
        print(f"{'PASS' if x['pass'] else 'FAIL'}  {x['test']:52} expected {x['expected']!s:8} got {x['status']}")
    record("C05.2", "security_matrix_envoy" if a.envoy else "security_matrix", {"tests": rows, "all_passed": all(x["pass"] for x in rows)})


if __name__ == "__main__":
    main()
