#!/usr/bin/env python3
# Tahakom MLOps course v6.6
"""Check emitted detection events against the privacy contract.

    kcat -b $KAFKA:9092 -t ds-events -C -o -200 -e > events.jsonl
    python tools/check_events.py --events events.jsonl
    python tools/check_events.py --events fixtures/sample_events.jsonl        # CPU route

Contract: metadata only (ids, class, bbox, timestamps, camera id). No frames,
thumbnails or base64 payloads, no free-text location, no person attributes.
"""
import argparse
import json
import re
from pathlib import Path

ALLOWED_TOP = {"version", "id", "@timestamp", "sensorId", "objects", "messageid", "mdsversion", "sensor", "object",
               "event", "place", "analyticsModule", "videoPath"}
FORBIDDEN = re.compile(r"(image|frame|thumbnail|jpeg|png|base64|face|plate|name)", re.I)
B64 = re.compile(r"^[A-Za-z0-9+/]{200,}={0,2}$")


def scan(obj, path=""):
    issues = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if FORBIDDEN.search(k):
                issues.append(f"forbidden field {path}{k}")
            issues += scan(v, f"{path}{k}.")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            issues += scan(v, f"{path}{i}.")
    elif isinstance(obj, str) and B64.match(obj):
        issues.append(f"binary-looking payload at {path}")
    return issues


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--events", required=True)
    a = ap.parse_args()
    lines = [x for x in Path(a.events).read_text().splitlines() if x.strip()]
    bad = {}
    for i, line in enumerate(lines):
        ev = json.loads(line)
        issues = scan(ev) + [f"unexpected top-level {k}" for k in ev if k not in ALLOWED_TOP]
        if issues:
            bad[i] = issues
    print(f"{len(lines)} events, {len(bad)} violating the contract")
    for i, issues in list(bad.items())[:10]:
        print(f"  event {i}: {issues}")
    raise SystemExit(1 if bad else 0)


if __name__ == "__main__":
    main()
