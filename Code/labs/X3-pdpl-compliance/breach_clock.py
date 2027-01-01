#!/usr/bin/env python3
# Tahakom MLOps course v6.5
"""PDPL breach clock for the C09.2 incident timeline.

    python breach_clock.py --incident-log ../C09.2-incident-response/incident.jsonl --personal-data \
        --subjects 1200 --categories "message text" "phone number" [--likely-harm]

When an incident touches personal data, a second clock starts at the moment
the organisation becomes aware: the controller notifies SDAIA within 72 hours.
Under the current Implementing Regulation that applies where the breach is
likely to harm data subjects; the draft amendments (consultation October to
November 2026) would require notification regardless of harm. Affected data
subjects are told without undue delay where harm is likely.

The script reads the timeline (the first 'declare' entry is the awareness
time unless --aware is given), prints the deadlines and a notification draft
skeleton for the DPO, and records it as evidence. The DPO decides; the
platform makes sure the facts and the clock are ready.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from mlopslab.evidence import record


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--incident-log", default="incident.jsonl")
    ap.add_argument("--aware", help="ISO time the organisation became aware (default: first declare entry)")
    ap.add_argument("--personal-data", action="store_true")
    ap.add_argument("--likely-harm", action="store_true")
    ap.add_argument("--subjects", type=int, default=0, help="approximate number of affected data subjects")
    ap.add_argument("--categories", nargs="*", default=[])
    a = ap.parse_args()
    entries = [json.loads(x) for x in Path(a.incident_log).read_text().splitlines()] if Path(a.incident_log).exists() else []
    if a.aware:
        aware = datetime.fromisoformat(a.aware.replace("Z", "+00:00"))
    else:
        dec = next((e for e in entries if e["kind"] == "declare"), None)
        if not Path(a.incident_log).exists():
            raise SystemExit(f"timeline file {a.incident_log} does not exist: play the tabletop first "
                             "(see the X3 README, Step 4) or pass --aware <ISO time>")
        if not dec:
            raise SystemExit(f"no 'declare' entry in {a.incident_log}; add one (timeline.py declare) or pass --aware")
        aware = datetime.fromtimestamp(dec["ts"], tz=timezone.utc)
    deadline = aware + timedelta(hours=72)
    out = {"personal_data": a.personal_data, "aware_at": aware.isoformat(timespec="minutes"),
           "sdaia_notify_by": deadline.isoformat(timespec="minutes"),
           "notify_sdaia_current_rule": a.personal_data and a.likely_harm,
           "notify_sdaia_draft_rule": a.personal_data,
           "notify_subjects": a.personal_data and a.likely_harm,
           "draft": {"what_happened": "; ".join(e["text"] for e in entries if e["kind"] == "note" and e.get("text"))
                     or "<from the timeline notes>", "when": aware.isoformat(timespec="minutes"),
                     "data_categories": a.categories, "approx_subjects": a.subjects,
                     "likely_consequences": "<DPO assessment>",
                     "measures_taken": [e.get("action") for e in entries if e["kind"] == "mitigate"],
                     "contact": "DPO (see capstone/governance/ropa.yaml)"}}
    if not a.personal_data:
        print("no personal data involved: the PDPL breach clock does not start (record why)")
    else:
        left = deadline - datetime.now(timezone.utc)
        print(f"aware at {out['aware_at']}; SDAIA notification due by {out['sdaia_notify_by']} "
              f"({max(left.total_seconds(), 0) / 3600:.1f} h left)")
        print(f"notify SDAIA under current rule: {out['notify_sdaia_current_rule']}; under the draft amendment: "
              f"{out['notify_sdaia_draft_rule']}; notify subjects: {out['notify_subjects']}")
    print(json.dumps(out["draft"], indent=2, ensure_ascii=False))
    record("X3", "breach_clock", out, route="cpu")


if __name__ == "__main__":
    main()
