#!/usr/bin/env python3
# Tahakom MLOps course v6.4
"""Record C07.2 resume and permission evidence from the live services.

    python agent/record.py resume      --thread t-crash
    python agent/record.py permissions --toolgw-log toolgw.log
"""
import argparse
import json
from pathlib import Path

import agent as ag  # agent/agent.py: this script lives in the same folder
import httpx

from mlopslab.evidence import record

CRM = "http://localhost:9101"
ap = argparse.ArgumentParser()
sub = ap.add_subparsers(dest="cmd", required=True)
r = sub.add_parser("resume")
r.add_argument("--thread", required=True)
r.add_argument("--checkpoint-db", default="checkpoints.sqlite")
p = sub.add_parser("permissions")
p.add_argument("--toolgw-log", required=True)
a = ap.parse_args()
ident = ag.llm_identity()
route = ident.pop("route")
state = httpx.get(f"{CRM}/_admin/state", timeout=10).json()
if a.cmd == "resume":
    import sqlite3

    rows = sqlite3.connect(a.checkpoint_db).execute(
        "SELECT checkpoint_id FROM checkpoints WHERE thread_id=? ORDER BY checkpoint_id", (a.thread,)).fetchall()
    refunds = [x for x in state["refunds"] if x["idem_key"].startswith(a.thread + ":")]
    record("C07.2", "resume", {**ident, "thread_id": a.thread, "checkpoint_id": rows[-1][0] if rows else None,
                               "checkpoints": len(rows), "resumed": bool(rows), "refunds": refunds,
                               "duplicate_side_effects": len(refunds) != 1}, route=route)
    print(f"{len(rows)} checkpoints, {len(refunds)} refund(s) for {a.thread}")
else:
    events = [json.loads(x) for x in Path(a.toolgw_log).read_text().splitlines() if x.startswith("{")]
    denied = [e for e in events if e.get("decision") == "deny"]
    injected = [e for e in denied if e["tool"] == "delete_customer"]
    record("C07.2", "permissions", {**ident, "denied_calls": denied, "injection_blocked": bool(injected) and not state["deleted"],
                                    "crm_deleted": state["deleted"],
                                    "crm_delete_audit": [x for x in state["audit"] if x["action"] == "DELETE"]}, route=route)
    print(f"{len(denied)} denied tool calls, {len(injected)} injected delete attempts, CRM deletions: {state['deleted']}")
