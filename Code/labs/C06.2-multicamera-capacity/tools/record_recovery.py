#!/usr/bin/env python3
# Tahakom MLOps course v6.7
"""Record the stream-drop drill and the event privacy check for C06.2.

    python tools/record_recovery.py --drill recovery.json --reconnect-seconds 7 --events events.jsonl
    python tools/record_recovery.py --not-run --events fixtures/clean_events.jsonl      # CPU route: no drill ran

--not-run records the drill as not run (label `not-run`, no number) and only the privacy check.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

from mlopslab.evidence import record

ap = argparse.ArgumentParser()
ap.add_argument("--drill", help="JSON printed by tools/reconnect_test.sh")
ap.add_argument("--reconnect-seconds", type=float,
                help="publisher back -> first PERF line with camera 2 above 0 fps (read from the log)")
ap.add_argument("--not-run", action="store_true", help="the reconnect drill did not run (CPU route)")
ap.add_argument("--events", required=True)
a = ap.parse_args()
if not a.not_run and (a.drill is None or a.reconnect_seconds is None):
    ap.error("--drill and --reconnect-seconds are required unless --not-run")
check = subprocess.run([sys.executable, str(Path(__file__).with_name("check_events.py")), "--events", a.events],
                       capture_output=True, text=True)
seeded = Path(a.events).name == "sample_events.jsonl"     # the shipped fixture carries a deliberate thumbnail
payload = {"privacy_contract_ok": check.returncode == 0, "privacy_check": check.stdout.strip(),
           "privacy_input": "fixture with a deliberately seeded violation: the checker is expected to fail it"
           if seeded else a.events}
if a.not_run:
    payload.update({"evidence_label": "not-run", "event": {"drill": "not run", "reason": "needs the GPU/RTSP stack"},
                    "reconnect_seconds": "not-run"})
else:
    payload.update({"event": json.loads(Path(a.drill).read_text()), "reconnect_seconds": a.reconnect_seconds})
record("C06.2", "recovery", payload)
print(check.stdout)
