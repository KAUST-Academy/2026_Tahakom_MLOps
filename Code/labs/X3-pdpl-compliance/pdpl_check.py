#!/usr/bin/env python3
# Tahakom MLOps course v6.5
"""Compare the record of processing activities with what is actually deployed.

    python pdpl_check.py                                   # RoPA vs Kafka retention vs sandbox region
    python pdpl_check.py --logs ../C05.2-secure-serving/gateway.log ../../model.log   # plus a raw-PII scan

A RoPA that nobody checks drifts from the system within weeks. Each check here
turns one PDPL-relevant statement into a test:

  retention   the retention in the RoPA equals the retention configured on the store
  location    every store is in the Kingdom, or its transfer names a mechanism and a risk assessment
  declared    the sandbox's cloud region appears in the RoPA (no undeclared processing location)
  logs        no raw national id, IBAN, card, phone or e-mail in the given log files
  readiness   items the draft amendments to the Implementing Regulation (consultation Oct-Nov 2026)
              would add: in-Kingdom storage, registration for transfers, DPIA for automated decisions

It is an engineering control, not legal advice: the DPO owns the conclusions.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import yaml

from mlopslab.evidence import record
from mlopslab.redact import PATTERNS

ROOT = Path(__file__).resolve().parents[2]
MECHANISMS = {"adequacy", "standard contractual clauses", "binding common rules", "certification", "binding code of conduct",
              "exception"}


def kafka_retention_days(path: Path) -> dict[str, float]:
    out = {}
    for doc in yaml.safe_load_all(path.read_text()):
        if doc and doc.get("kind") == "KafkaTopic":
            ms = float(doc["spec"]["config"]["retention.ms"])
            out[doc["metadata"]["name"]] = ms / 86_400_000
    return out


def tfvars_region(path: Path) -> str | None:
    m = re.search(r'^region\s*=\s*"([^"]+)"', path.read_text(), re.M) if path.exists() else None
    return m.group(1) if m else None


def scan_logs(paths: list[str]) -> list[dict]:
    found = []
    for p in paths:
        if not Path(p).exists():
            raise SystemExit(f"log file not found: {p} (run the C05.2 gateway and the C09.1 trace demo first, see the README)")
        text = Path(p).read_text(errors="replace")
        text = re.sub(r"\[[a-z_]+:[0-9a-f]{8}\]", "", text)          # already-redacted tags are fine
        for kind, pat in PATTERNS:
            n = len(pat.findall(text))
            if n:
                found.append({"file": p, "kind": kind, "matches": n})
    return found


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ropa", default=str(ROOT / "capstone/governance/ropa.yaml"))
    ap.add_argument("--topics", default=str(ROOT / "capstone/deploy/platform/kafka-topics.yaml"))
    ap.add_argument("--tfvars", default=str(ROOT / "platform/terraform/sandbox/team.tfvars.example"))
    ap.add_argument("--logs", nargs="*", default=[])
    a = ap.parse_args()
    ropa = yaml.safe_load(Path(a.ropa).read_text())
    inside = set(ropa["in_kingdom_locations"])
    topics = kafka_retention_days(Path(a.topics))
    checks, readiness = [], []

    def check(name, ok, detail):
        checks.append({"check": name, "pass": bool(ok), "detail": detail})

    locations = set()
    for act in ropa["activities"]:
        missing = [k for k in ("purpose", "lawful_basis", "stores", "classification") if not act.get(k)]
        if act.get("classification") not in (None, "top_secret", "secret", "restricted", "public"):
            missing.append("valid classification")
        check(f"{act['id']} complete", not missing, f"missing: {missing}" if missing else "purpose, basis, classification, stores")
        personal = bool(act.get("data_subjects"))
        for st in act["stores"]:
            locations.add(st["location"])
            if st["kind"] == "kafka_topic":
                cfg = topics.get(st["ref"])
                check(f"{act['id']} retention {st['ref']}", cfg is not None and abs(cfg - st["retention_days"]) < 0.01,
                      f"RoPA {st['retention_days']} d, configured {round(cfg, 2) if cfg is not None else 'missing'} d")
            if st["location"] not in inside:
                t = next((x for x in act.get("transfers", []) if x["to"] == st["location"]), None)
                ok = t is not None and (not t.get("personal_data", True) or
                                         (t.get("mechanism") in MECHANISMS and t.get("risk_assessment")))
                check(f"{act['id']} location {st['location']}", ok,
                      "declared transfer" if ok else "outside the Kingdom without mechanism and risk assessment")
                if personal and t and t.get("personal_data", True):
                    readiness.append(f"{act['id']}: personal data stored outside the Kingdom (draft Art. 23 localisation)")
        if personal and any(t.get("personal_data", True) for t in act.get("transfers", [])):
            readiness.append(f"{act['id']}: transfers abroad would require registration (draft Art. 34)")
        if act.get("automated_decision") or act.get("sensitive"):
            readiness.append(f"{act['id']}: DPIA trigger (automated decision or sensitive data, draft Art. 25)")

    region = tfvars_region(Path(a.tfvars))
    if region:
        check("sandbox region declared", f"aws-{region}" in locations, f"aws-{region}")
    if a.logs:
        leaks = scan_logs(a.logs)
        check("logs free of raw PII", not leaks, leaks or f"{len(a.logs)} files clean")

    for c in checks:
        print(f"{'PASS' if c['pass'] else 'FAIL'}  {c['check']:42} {c['detail']}")
    print("\nDraft-amendment readiness (not failures today):")
    for r in readiness:
        print("  -", r)
    ok = all(c["pass"] for c in checks)
    record("X3", "pdpl_check", {"checks": checks, "all_passed": ok, "readiness": readiness,
                                "ropa_reviewed": str(ropa.get("reviewed"))}, route="cpu")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
