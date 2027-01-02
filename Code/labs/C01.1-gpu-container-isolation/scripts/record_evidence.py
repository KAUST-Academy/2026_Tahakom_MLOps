#!/usr/bin/env python3
# Tahakom MLOps course v6.7
"""Collect C01.1 evidence from the live cluster into evidence/C01.1/*.json.

    python scripts/record_evidence.py runtime   --probe-log probe.json --compat compat.json
    python scripts/record_evidence.py placement --job gpu-probe --namespace team-a
    python scripts/record_evidence.py denials   --results denials.json
    python scripts/record_evidence.py restart   --before before.json --after after.json
    python scripts/record_evidence.py manifests --dir manifests
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

from mlopslab.evidence import record

LAB = "C01.1"


def kubectl_json(*args: str) -> dict:
    return json.loads(subprocess.check_output(["kubectl", *args, "-o", "json"], text=True))


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("runtime")
    r.add_argument("--probe-log", required=True)
    r.add_argument("--compat", required=True)
    p = sub.add_parser("placement")
    p.add_argument("--job", default="gpu-probe")
    p.add_argument("--namespace", default="team-a")
    d = sub.add_parser("denials")
    d.add_argument("--results", required=True)
    rs = sub.add_parser("restart")
    rs.add_argument("--before", required=True)
    rs.add_argument("--after", required=True)
    m = sub.add_parser("manifests")
    m.add_argument("--dir", default="manifests")
    a = ap.parse_args()

    if a.cmd == "runtime":
        probe = json.loads(Path(a.probe_log).read_text().strip().splitlines()[-1])
        compat = json.loads(Path(a.compat).read_text())
        record(LAB, "runtime", {"probe": probe, "compat_check": compat,
                                "kernel_ok": probe.get("kernel", {}).get("ok", probe.get("route") == "cpu")})
    elif a.cmd == "placement":
        pods = kubectl_json("get", "pods", "-n", a.namespace, "-l", f"job-name={a.job}")["items"]
        if not pods:
            raise SystemExit(f"no pods for job {a.job}; is it admitted? kubectl get workloads -n {a.namespace}")
        pod = pods[0]
        node = kubectl_json("get", "node", pod["spec"]["nodeName"])
        wl = kubectl_json("get", "workloads", "-n", a.namespace)["items"]
        record(LAB, "placement", {
            "pod": pod["metadata"]["name"],
            "node": pod["spec"]["nodeName"],
            "gpu_product": node["metadata"]["labels"].get("nvidia.com/gpu.product"),
            "sharing_mode": node["metadata"]["labels"].get("nvidia.com/device-plugin.config", "exclusive"),
            "image_digest": pod["status"]["containerStatuses"][0]["imageID"],
            "requests": pod["spec"]["containers"][0]["resources"],
            "kueue_workloads": [{"name": w["metadata"]["name"],
                                 "admitted": any(c["type"] == "Admitted" and c["status"] == "True"
                                                 for c in w.get("status", {}).get("conditions", []))} for w in wl],
        })
    elif a.cmd == "denials":
        results = json.loads(Path(a.results).read_text())
        # Tests with expect_refusal=false (D4) document a non-refusal and do not count.
        all_denied = all(t["denied"] for t in results if t.get("expect_refusal", True))
        record(LAB, "denials", {"tests": results, "all_denied": all_denied})
        if not all_denied:
            bad = [t["test"] for t in results if t.get("expect_refusal", True) and not t["denied"]]
            raise SystemExit(f"recorded, but NOT everything was refused: {', '.join(bad)} - fix before you hand in")
    elif a.cmd == "restart":
        def last_line(path: str) -> dict:
            lines = Path(path).read_text().strip().splitlines()
            if not lines:
                raise SystemExit(f"{path} is empty: the probe has printed nothing to `kubectl logs` yet "
                                 "(wait until the pod is Running, then `kubectl logs ... | tail -1 > file`)")
            return json.loads(lines[-1])

        before, after = last_line(a.before), last_line(a.after)
        uuid = lambda x: [g.get("uuid") for g in x.get("gpus", [])]  # noqa: E731
        # On the CPU route there is no GPU UUID: the comparison is not applicable, not "true".
        same_gpu = (uuid(before) == uuid(after)) if uuid(before) else "n/a (no GPU on this route)"
        record(LAB, "restart", {"before": before, "after": after,
                                "same_gpu_after_restart": same_gpu,
                                "restart_detected": after.get("restart_marker") or before["pod"] != after["pod"]})
    elif a.cmd == "manifests":
        files = sorted(Path(a.dir).glob("*.yaml"))
        record(LAB, "manifests", {"files": {f.name: "sha256:" + hashlib.sha256(f.read_bytes()).hexdigest()
                                            for f in files}})


if __name__ == "__main__":
    main()
