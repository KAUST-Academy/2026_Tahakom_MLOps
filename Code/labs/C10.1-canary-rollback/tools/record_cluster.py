#!/usr/bin/env python3
"""Record the cluster canary: rollout status, analysis runs and the release tuple.

    python tools/record_cluster.py --namespace team-a-staging --rollout intent --rollback-seconds 4
"""
import argparse
import json
import subprocess

from mlopslab.evidence import record

ap = argparse.ArgumentParser()
ap.add_argument("--namespace", default="team-a-staging")
ap.add_argument("--rollout", default="intent")
ap.add_argument("--rollback-seconds", type=float, required=True, help="abort -> stable weight 100 and healthy")
a = ap.parse_args()
k = lambda *x: json.loads(subprocess.check_output(["kubectl", "-n", a.namespace, *x, "-o", "json"]))  # noqa: E731
ro = k("get", "rollout", a.rollout)
runs = k("get", "analysisruns")["items"]
tpl = ro["spec"]["template"]
record("C10.1", "canary", {
    "steps": ro["spec"]["strategy"]["canary"]["steps"],
    "analysis": [{"name": r["metadata"]["name"], "phase": r["status"].get("phase"),
                  "metrics": [{"name": m["name"], "phase": m.get("phase"),
                               "values": [x.get("value") for x in m.get("measurements", [])]}
                              for m in r["status"].get("metricResults", [])]} for r in runs],
    "aborted": ro["status"].get("abort", False) or any(c.get("reason") == "RolloutAborted" for c in ro["status"].get("conditions", [])),
    "rollback_seconds": a.rollback_seconds, "phase": ro["status"].get("phase")})
c = tpl["spec"]["containers"][0]
record("C10.1", "release_tuple", {"image": c["image"],
                                  "model": next((e["value"] for e in c.get("env", []) if e["name"] == "MODEL_VERSION"), None),
                                  "config": {e["name"]: e.get("value") for e in c.get("env", [])},
                                  "features": tpl["metadata"].get("annotations", {}).get("release.mlops/tuple")})
print("recorded")
