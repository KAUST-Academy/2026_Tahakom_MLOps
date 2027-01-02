#!/usr/bin/env python3
# Tahakom MLOps course v6.7
"""Join JSON log lines from every tier by trace id and check redaction.

    python tools/correlate.py --trace-id <id> --logs gateway.log model.log [--record]
"""
import argparse
import json
import re
from pathlib import Path

LEAKS = [re.compile(r"\b[12]\d{9}\b"), re.compile(r"\b05\d{8}\b"), re.compile(r"Bearer\s+ey"),
         re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")]

ap = argparse.ArgumentParser()
ap.add_argument("--trace-id", required=True)
ap.add_argument("--logs", nargs="+", required=True)
ap.add_argument("--record", action="store_true")
a = ap.parse_args()
def strings(obj):
    """Yield every string value in a JSON document (numbers such as timestamps are not PII)."""
    if isinstance(obj, dict):
        for v in obj.values():
            yield from strings(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from strings(v)
    elif isinstance(obj, str):
        yield obj


events, leaks = [], []
for path in a.logs:
    for line in Path(path).read_text(errors="ignore").splitlines():
        try:
            values = list(strings(json.loads(line))) if line.lstrip().startswith("{") else [line]
        except json.JSONDecodeError:
            values = [line]
        if any(p.search(v) for v in values for p in LEAKS):
            leaks.append(f"{path}: {line[:120]}")
        if a.trace_id in line and line.lstrip().startswith("{"):
            ev = json.loads(line)
            ev["_source"] = Path(path).name
            events.append(ev)
events.sort(key=lambda e: e.get("ts", 0))
for e in events:
    print(f"{e.get('ts')}  {e['_source']:14} {e.get('event'):9} status={e.get('status')} "
          f"tenant={e.get('tenant')} version={e.get('model_version')} ms={e.get('elapsed_ms') or e.get('latency_ms')} "
          f"pii_kinds={e.get('pii_kinds')}")
print(f"\n{len(events)} correlated events; redaction {'OK' if not leaks else 'LEAKS: ' + str(leaks[:3])}")
if a.record:
    from mlopslab.evidence import record

    record("C09.1", "correlated_trace", {"trace_id": a.trace_id, "spans": events, "redaction_ok": not leaks,
                                         "leaks": leaks[:5], "sources": a.logs})
