#!/usr/bin/env python3
# Tahakom MLOps course v6.6
"""Sample replicas, readiness, in-flight load and p95 every 10 s while a test runs.

    PROM_URL=http://localhost:9090 python tools/trace_replicas.py --namespace team-a-staging \
        --deployment team-a-intent-staging-intent --minutes 14 --out results/trace.csv
    python tools/trace_replicas.py --record --out results/trace.csv --scaledobject keda/scaledobject-intent.yaml
"""
import argparse
import csv
import json
import os
import subprocess
import time
import urllib.parse
import urllib.request
from pathlib import Path

PROM = os.environ.get("PROM_URL", "http://localhost:9090")


def prom(q: str) -> float | None:
    url = f"{PROM}/api/v1/query?{urllib.parse.urlencode({'query': q})}"
    try:
        res = json.load(urllib.request.urlopen(url, timeout=10))["data"]["result"]
        return round(float(res[0]["value"][1]), 3) if res else None
    except Exception:
        return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--namespace", default="team-a-staging")
    ap.add_argument("--deployment", default="team-a-intent-staging-intent")
    ap.add_argument("--minutes", type=float, default=14)
    ap.add_argument("--out", default="results/trace.csv")
    ap.add_argument("--record", action="store_true", help="record evidence from an existing trace")
    ap.add_argument("--scaledobject", default="keda/scaledobject-intent.yaml")
    a = ap.parse_args()
    if a.record:
        import yaml

        from mlopslab.evidence import record

        so = yaml.safe_load(Path(a.scaledobject).read_text())["spec"]
        rows = list(csv.DictReader(open(a.out)))
        record("C08.2", "scaling_policy", {"signal": so["triggers"][0]["metadata"].get("query", so["triggers"][0]["type"]),
                                           "threshold": so["triggers"][0]["metadata"].get("threshold"),
                                           "min_replicas": so["minReplicaCount"], "max_replicas": so["maxReplicaCount"],
                                           "fallback": so.get("fallback"), "behavior": so.get("advanced")})
        record("C08.2", "demand_trace", {"rows": rows, "max_replicas_seen": max(int(r["replicas"] or 0) for r in rows)})
        print(f"recorded {len(rows)} trace rows")
        return
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    ns, dep = a.namespace, a.deployment
    with open(a.out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["t", "replicas", "ready", "rps", "inflight", "p95_ms", "keda_fallback"])
        t0 = time.time()
        while time.time() - t0 < a.minutes * 60:
            d = json.loads(subprocess.check_output(["kubectl", "-n", ns, "get", "deploy", dep, "-o", "json"]))
            so = subprocess.run(["kubectl", "-n", ns, "get", "scaledobject", "-o",
                                 "jsonpath={.items[0].status.conditions[?(@.type=='Fallback')].status}"],
                                capture_output=True, text=True).stdout
            w.writerow([round(time.time() - t0), d["spec"].get("replicas"), d["status"].get("readyReplicas", 0),
                        prom(f'sum(rate(intent_requests_total{{namespace="{ns}"}}[1m]))'),
                        prom(f'sum(intent_inflight_requests{{namespace="{ns}"}})'),
                        prom(f'1000 * histogram_quantile(0.95, sum by (le) (rate(intent_request_seconds_bucket{{namespace="{ns}"}}[1m])))'),
                        so])
            f.flush()
            time.sleep(10)


if __name__ == "__main__":
    main()
