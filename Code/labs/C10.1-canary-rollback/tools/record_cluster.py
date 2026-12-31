#!/usr/bin/env python3
# Tahakom MLOps course v6.4
"""Record the cluster canary: rollout status, analysis runs and the release tuple.

    python tools/record_cluster.py --namespace team-a-staging --rollout intent --rollback-seconds 4
"""
from release import validate, config_digest
import argparse
import math
import json
import subprocess

from mlopslab.evidence import record, accept_cluster
from uuid import uuid4

def scoped_runs(ro, runs):
    revision_key = "rollout.argoproj.io/revision"
    uid = ro["metadata"]["uid"]
    revision = ro["metadata"]["annotations"][revision_key]
    selected = []
    for run in runs:
        meta = run["metadata"]
        owned = any(ref.get("uid") == uid and ref.get("kind") == "Rollout"
                    for ref in meta.get("ownerReferences", []))
        if owned and meta.get("annotations", {}).get(revision_key) == revision:
            selected.append(run)
    if not selected:
        raise ValueError("No AnalysisRun matches the Rollout UID and revision. Check before undo.")
    return {"rollout_uid": uid, "revision": revision}, selected


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--namespace", default="team-a-staging")
    ap.add_argument("--rollout", default="intent")
    ap.add_argument("--rollback-seconds", type=float, required=True, help="abort -> stable weight 100 and healthy")
    a = ap.parse_args()
    if not math.isfinite(a.rollback_seconds) or a.rollback_seconds < 0:
        ap.error("Invalid recovery time")
    k = lambda *x: json.loads(subprocess.check_output(["kubectl", "-n", a.namespace, *x, "-o", "json"]))  # noqa: E731
    ro = k("get", "rollout", a.rollout)
    identity = validate(ro)
    context, runs = scoped_runs(ro, k("get", "analysisruns")["items"])
    context.update({"tuple": identity, "run_id": uuid4().hex})
    tpl = ro["spec"]["template"]
    canary = record("C10.1", "canary", {**context,
        "analysis_runs": runs,
        "steps": ro["spec"]["strategy"]["canary"]["steps"],
        "analysis": [{"name": r["metadata"]["name"], "phase": r["status"].get("phase"),
                      "metrics": [{"name": m["name"], "phase": m.get("phase"),
                                   "values": [x.get("value") for x in m.get("measurements", [])]}
                                  for m in r["status"].get("metricResults", [])]} for r in runs],
        "aborted": ro["status"].get("abort", False) or any(c.get("reason") == "RolloutAborted" for c in ro["status"].get("conditions", [])),
        "rollback_seconds": a.rollback_seconds, "phase": ro["status"].get("phase")}, route="cluster")
    c = tpl["spec"]["containers"][0]
    release = record("C10.1", "release_tuple", {**context, "config_digest": config_digest(c), "image": c["image"],
                                      "model": next((e["value"] for e in c.get("env", []) if e["name"] == "MODEL_VERSION"), None),
                                      "config": {e["name"]: e.get("value") for e in c.get("env", [])},
                                      "features": "schema-v1"}, route="cluster")
    print("Archived both records. Index:", accept_cluster(canary, release))

if __name__ == "__main__":
    main()
