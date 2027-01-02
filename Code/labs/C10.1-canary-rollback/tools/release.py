# Tahakom MLOps course v6.7
"""Prepare one versioned candidate, gate it, then atomically patch the staging Rollout."""
import argparse
import hashlib
import copy
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

VERSION = "model.mlops/version"
TUPLE = "release.mlops/tuple"


def config_digest(server):
    """Hash the declared launch configuration, including ordered environment entries."""
    config = {k: server.get(k) or [] for k in ("command", "args", "env", "envFrom")}
    raw = json.dumps(config, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return "sha256:" + hashlib.sha256(raw.encode()).hexdigest()


def annotation(image, version, server):
    return f"image={image} model=icop-intent/{version} config={config_digest(server)} features=schema-v1"


def validate(obj):
    tpl = obj["spec"]["template"]
    meta = tpl["metadata"]
    init = tpl["spec"]["initContainers"][0]
    cmd = init["command"]
    server = tpl["spec"]["containers"][0]
    image = server["image"]
    version = meta["labels"][VERSION]
    if not re.fullmatch(r"[a-z0-9][a-z0-9._:/-]*@sha256:[0-9a-f]{64}", image):
        raise ValueError("image is not a digest")
    if (obj["kind"] != "Rollout" or obj["metadata"]["name"] != "intent"
            or not re.fullmatch("[1-9][0-9]*", version)
            or obj["metadata"]["labels"][VERSION] != version
            or init["image"] != image or cmd.count("--version") != 1
            or cmd[cmd.index("--version")+1] != version or cmd[cmd.index("--name")+1] != "icop-intent"
            or [e.get("value") for e in server["env"] if e["name"] == "MODEL_VERSION"] != [version]
            or meta["annotations"][TUPLE] != annotation(image, version, server)):
        raise ValueError("release tuple differs from the version, image or configured template")
    return meta["annotations"][TUPLE]


def candidate(current, version, latency, fraction, wrong):
    validate(current)
    obj = copy.deepcopy(current)
    tpl = obj["spec"]["template"]
    obj["metadata"]["labels"][VERSION] = tpl["metadata"]["labels"][VERSION] = version
    cmd = tpl["spec"]["initContainers"][0]["command"]
    cmd[cmd.index("--version")+1] = version
    c = tpl["spec"]["containers"][0]
    updates = dict(MODEL_VERSION=version, INJECT_LATENCY_MS=str(latency),
                   INJECT_LATENCY_FRACTION=str(fraction), INJECT_WRONG_RATE=str(wrong))
    c["env"] = [e for e in c["env"] if e["name"] not in updates] + [
        {"name": k, "value": v} for k, v in updates.items()]
    tpl["metadata"]["annotations"][TUPLE] = annotation(c["image"], version, c)
    validate(obj)
    return obj


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("version")
    for key, kind in (("latency", int), ("fraction", float), ("wrong", float)):
        parser.add_argument(key, nargs="?", type=kind, default=0)
    a = parser.parse_args()
    ns = os.getenv("NS", "team-a-staging")
    if ns != "team-a-staging" or a.latency < 0 or not (0 <= a.fraction <= 1 and 0 <= a.wrong <= 1):
        parser.error("Use the staging namespace, nonnegative latency and fractions in [0,1].")
    if any((a.latency, a.fraction, a.wrong)) and os.getenv("DEMO_FAULTS") != "1":
        parser.error("Fault injection requires DEMO_FAULTS=1 in staging.")
    kubectl = ["kubectl", "-n", ns]
    current = json.loads(subprocess.check_output(kubectl + ["get", "rollout", "intent", "-o", "json"]))
    obj = candidate(current, a.version, a.latency, a.fraction, a.wrong)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)/"candidate.json"
        path.write_text(json.dumps(obj))
        subprocess.run([sys.executable, str(Path(__file__).with_name("governance_gate.py")),
                        "--route", "cluster", "--rollout", str(path), "--approver", os.environ["APPROVER"],
                        "--logs", os.environ["GATEWAY_LOG"], os.environ["MODEL_LOG"], "--record"], check=True)
        patch = [{"op": "test", "path": "/metadata/resourceVersion", "value": current["metadata"]["resourceVersion"]},
                 {"op": "replace", "path": "/metadata/labels", "value": obj["metadata"]["labels"]},
                 {"op": "replace", "path": "/spec/template", "value": obj["spec"]["template"]}]
        live = json.loads(subprocess.check_output(kubectl + ["patch", "rollout", "intent", "--type=json",
                                                             "-p", json.dumps(patch), "-o", "json"]))
        if validate(live) != validate(obj):
            raise SystemExit("Unexpected live release tuple. Inspect the Rollout immediately.")
        print(validate(live))


if __name__ == "__main__":
    main()
