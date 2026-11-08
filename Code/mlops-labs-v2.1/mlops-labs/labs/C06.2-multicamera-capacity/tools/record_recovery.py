#!/usr/bin/env python3
"""Record the stream-drop drill and the event privacy check for C06.2.

    python tools/record_recovery.py --drill recovery.json --reconnect-seconds 7 --events events.jsonl
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

from mlopslab.evidence import record

ap = argparse.ArgumentParser()
ap.add_argument("--drill", required=True, help="JSON printed by tools/reconnect_test.sh")
ap.add_argument("--reconnect-seconds", type=float, required=True,
                help="publisher back -> first PERF line with camera 2 above 0 fps (read from the log)")
ap.add_argument("--events", required=True)
a = ap.parse_args()
check = subprocess.run([sys.executable, str(Path(__file__).with_name("check_events.py")), "--events", a.events],
                       capture_output=True, text=True)
record("C06.2", "recovery", {"event": json.loads(Path(a.drill).read_text()), "reconnect_seconds": a.reconnect_seconds,
                             "privacy_contract_ok": check.returncode == 0, "privacy_check": check.stdout.strip()})
print(check.stdout)
