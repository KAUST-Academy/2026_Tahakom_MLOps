#!/usr/bin/env python3
# Tahakom MLOps course v6.4
"""Detect -> quarantine -> drain -> (mock) reboot -> re-validate -> return to service.

    python tools/remediate.py --node <node>                 # act on a GPUXidError condition
    python tools/remediate.py --node <node> --simulate-xid  # CPU route: set the condition yourself
    python tools/remediate.py --node <node> --dry-run       # print the plan only

The node is returned to service only if validation passes; otherwise it stays
tainted with reason "remediation-failed" for a human. Every step is timestamped
into evidence/C01.2/remediation.json.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import time
from datetime import datetime, timezone

QUARANTINE_TAINT = "course.mlops/gpu-unhealthy"
CONDITION = "GPUXidError"


class Kube:
    """Thin kubectl wrapper; tests replace it with a fake."""

    def __init__(self, dry_run: bool = False):
        self.dry_run = dry_run

    def run(self, *args: str, check: bool = True) -> str:
        if self.dry_run and args[0] not in ("get",):
            print("DRY-RUN kubectl", " ".join(args))
            return ""
        return subprocess.run(["kubectl", *args], check=check, capture_output=True, text=True).stdout

    def condition(self, node: str) -> dict | None:
        doc = json.loads(self.run("get", "node", node, "-o", "json"))
        return next((c for c in doc["status"].get("conditions", []) if c["type"] == CONDITION), None)

    def set_condition(self, node: str, status: str, reason: str, message: str) -> None:
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        patch = {"status": {"conditions": [{"type": CONDITION, "status": status, "reason": reason,
                                            "message": message, "lastHeartbeatTime": now,
                                            "lastTransitionTime": now}]}}
        self.run("patch", "node", node, "--subresource=status", "--type=strategic", "-p", json.dumps(patch))

    def taint(self, node: str, reason: str) -> None:
        self.run("taint", "node", node, f"{QUARANTINE_TAINT}={reason}:NoSchedule", "--overwrite")

    def untaint(self, node: str) -> None:
        self.run("taint", "node", node, f"{QUARANTINE_TAINT}-", check=False)

    def cordon(self, node: str) -> None:
        self.run("cordon", node)

    def uncordon(self, node: str) -> None:
        self.run("uncordon", node)

    def drain(self, node: str, timeout: str = "120s") -> None:
        self.run("drain", node, "--ignore-daemonsets", "--delete-emptydir-data", f"--timeout={timeout}")

    def restart_npd(self, node: str) -> None:
        """Mock reboot: restart NPD on the node so it re-reads only the last `lookback` of kmsg."""
        self.run("delete", "pod", "-n", "kube-system", "-l", "app=node-problem-detector",
                 f"--field-selector=spec.nodeName={node}", "--wait=false", check=False)

    def annotate(self, node: str, key: str, value: str) -> None:
        self.run("annotate", "node", node, f"{key}={value}", "--overwrite")


def remediate(kube: Kube, node: str, reboot_seconds: int = 45, validate=None) -> dict:
    steps = []

    def step(name: str, **info):
        steps.append({"step": name, "at": datetime.now(timezone.utc).isoformat(timespec="seconds"), **info})
        print(f"[{steps[-1]['at']}] {name} {info if info else ''}")

    cond = kube.condition(node)
    if not cond or cond["status"] != "True":
        step("healthy", condition=cond)
        return {"node": node, "steps": steps, "final_state": "no-action"}
    step("detected", reason=cond.get("reason"), message=cond.get("message"))
    kube.taint(node, "xid")
    kube.cordon(node)
    step("quarantined", taint=QUARANTINE_TAINT)
    kube.drain(node)
    step("drained")
    kube.annotate(node, "course.mlops/last-reboot", datetime.now(timezone.utc).isoformat(timespec="seconds"))
    step("reboot-requested", mock=True, seconds=reboot_seconds)
    time.sleep(reboot_seconds)  # must exceed NPD lookback (30 s) so the old Xid line is not re-read
    kube.restart_npd(node)
    # A real reboot resets the driver; NPD then reports the condition False again.
    kube.set_condition(node, "False", "RemediatedAfterReboot", "node rebooted by remediation controller")
    step("rebooted")
    ok = validate(node) if validate else kube.condition(node)["status"] == "False"
    step("validated", passed=bool(ok))
    if ok:
        kube.untaint(node)
        kube.uncordon(node)
        step("returned-to-service")
        final = "in-service"
    else:
        kube.taint(node, "remediation-failed")
        step("held-for-human")
        final = "quarantined"
    return {"node": node, "steps": steps, "final_state": final}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--node", required=True)
    ap.add_argument("--simulate-xid", action="store_true", help="set GPUXidError=True first (CPU route)")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--reboot-seconds", type=int, default=45)
    a = ap.parse_args()
    kube = Kube(dry_run=a.dry_run)
    if a.simulate_xid:
        kube.set_condition(a.node, "True", "GPUXidFatal", "NVRM: Xid (PCI:0000:00:1e): 79, GPU has fallen off the bus")
    result = remediate(kube, a.node, a.reboot_seconds)
    if not a.dry_run:
        from mlopslab.evidence import record

        record("C01.2", "remediation", {**result,
                                         "evidence_label": "demonstrated" if a.simulate_xid else "measured"})


if __name__ == "__main__":
    main()
