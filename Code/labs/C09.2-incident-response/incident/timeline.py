#!/usr/bin/env python3
# Tahakom MLOps course v6.7
"""Incident timeline for the scribe: every entry timestamped, MTTD/MTTM computed at the end.

    python incident/timeline.py inject   --scenario S3 --by instructor      # only writes the entry: incident/inject.sh S3 injects
    python incident/timeline.py alert    --name IntentErrorBudgetBurnFast    # or the Alertmanager webhook below
    python incident/timeline.py declare  --sev 2 --by alice
    python incident/timeline.py note     --text "error ratio 48 %, started 10:02, only v7 pods"
    python incident/timeline.py mitigate --action "git revert 3f2c1 (model v7 -> v6)" --by bob
    python incident/timeline.py resolve  --by alice
    python incident/timeline.py summary  [--record]

Webhook receiver for Alertmanager (the kube-prometheus-stack values route here):
    uvicorn incident.timeline:app --port 8080
"""
from __future__ import annotations

import argparse
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

LOG = Path(os.environ.get("INCIDENT_LOG", "incident.jsonl"))


def add(kind: str, **kv) -> dict:
    e = {"ts": time.time(), "at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "kind": kind, **kv}
    with LOG.open("a") as f:
        f.write(json.dumps(e) + "\n")
    return e


def entries() -> list[dict]:
    return [json.loads(x) for x in LOG.read_text().splitlines()] if LOG.exists() else []


def summary() -> dict:
    es = entries()
    first = lambda k: next((e for e in es if e["kind"] == k), None)  # noqa: E731
    inj, al, dec, mit, res = (first(k) for k in ("inject", "alert", "declare", "mitigate", "resolve"))
    # detection is whichever came first: a human may notice before the alert fires
    detect = min((x for x in (al, dec) if x), key=lambda e: e["ts"], default=None)
    mins = lambda a, b: round((b["ts"] - a["ts"]) / 60, 1) if a and b else None  # noqa: E731
    return {"scenario": inj.get("scenario") if inj else None, "severity": dec.get("sev") if dec else None,
            "mttd_min": mins(inj, detect), "detected_by": ("alert" if detect is al else "human") if detect else "not detected",
            "mttm_min": mins(inj, mit), "time_to_resolve_min": mins(inj, res), "timeline": es}


try:
    from fastapi import FastAPI, Request

    app = FastAPI(title="incident timeline")

    @app.post("/alert")
    async def alert(request: Request):
        body = await request.json()
        for a in body.get("alerts", []):
            add("alert" if a.get("status") == "firing" else "alert_resolved", name=a["labels"].get("alertname"),
                severity=a["labels"].get("severity"))
        return {"ok": True}
except ImportError:  # pragma: no cover
    pass


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("kind", choices=["inject", "alert", "declare", "note", "mitigate", "resolve", "summary"])
    ap.add_argument("--scenario")
    ap.add_argument("--name")
    ap.add_argument("--sev", type=int)
    ap.add_argument("--text")
    ap.add_argument("--action")
    ap.add_argument("--by", default="unknown", help="a role (IC, scribe, SME), not a login name")
    ap.add_argument("--record", action="store_true")
    a = ap.parse_args()
    if a.kind == "summary":
        s = summary()
        print(json.dumps({k: v for k, v in s.items() if k != "timeline"}, indent=2))
        if a.record:
            from mlopslab.evidence import record

            record("C09.2", "incident", s)
        return
    e = add(a.kind, **{k: v for k, v in {"scenario": a.scenario, "name": a.name, "sev": a.sev, "text": a.text,
                                          "action": a.action, "by": a.by}.items() if v is not None})
    print(json.dumps(e))


if __name__ == "__main__":
    main()
