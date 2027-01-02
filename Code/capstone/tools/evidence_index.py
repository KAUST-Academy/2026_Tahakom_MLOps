#!/usr/bin/env python3
# Tahakom MLOps course v6.7
"""Build EVIDENCE.md: every evidence record, its key identities, and rubric coverage.

    python capstone/tools/evidence_index.py               # writes capstone/EVIDENCE.md
    python capstone/tools/evidence_index.py --strict      # exit 1 if a rubric area has no evidence

This is the page a grader opens for the five-minute audit walk: from the
served prediction to model version, run, dataset digest and gate decision.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import yaml

from mlopslab.evidence import EVIDENCE_DIR

HERE = Path(__file__).resolve().parents[1]
ID_KEYS = ("run_id", "model_id", "version", "model_digest", "digest", "test_digest", "trace_id", "checkpoint_id",
           "snapshot", "corpus_snapshot", "verdict", "decision", "image_digest")


def identities(obj, prefix="", out=None, depth=0):
    out = {} if out is None else out
    if depth > 3:
        return out
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in ID_KEYS and isinstance(v, (str, int, float)):
                out[f"{prefix}{k}"] = str(v)[:40]
            elif isinstance(v, dict):
                identities(v, f"{prefix}{k}.", out, depth + 1)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--strict", action="store_true")
    a = ap.parse_args()
    records = {}
    for p in sorted(EVIDENCE_DIR.glob("*/*.json")):
        if p.parent.name == "C10.1" and p.name == "accepted.json":
            continue
        doc = json.loads(p.read_text())
        records[f"{p.parent.name}/{p.stem}"] = doc
    accepted = EVIDENCE_DIR / "C10.1/accepted.json"
    if accepted.exists():
        index = json.loads(accepted.read_text())
        for key, relative in index["records"].items():
            records["C10.1/" + key] = json.loads((accepted.parent / relative).read_text())
    rubric = yaml.safe_load((HERE / "rubric.yaml").read_text())["areas"]
    lines = ["# Capstone evidence index", "", f"{len(records)} records under `{EVIDENCE_DIR}`.", "",
             "## Rubric coverage", "", "| Area | Weight | Evidence present | Missing |", "|---|---|---|---|"]
    eligible = set(records)
    if not records.get("capstone/soak", {}).get("data", {}).get("resilience_passed"):
        eligible.discard("capstone/soak")
    if records.get("C10.1/governance_gate", {}).get("data", {}).get("decision") != "PROMOTE":
        eligible.discard("C10.1/governance_gate")
    if accepted.exists():
        lines = lines[:-2]
        lines.extend(["", f"Cluster evidence for {index['rollout_uid']} revision {index['revision']}", ""])
        lines.extend(f"- {k} — `{v}`" for k, v in index["records"].items())
        lines.extend(["", "| Area | Weight | Evidence present | Missing |", "|---|---|---|---|"])
    else:
        eligible.discard("C10.1/governance_gate")
        eligible.discard("C10.1/canary")
    missing_any = not {"capstone/soak", "C10.1/governance_gate"}.issubset(eligible)
    for area, spec in rubric.items():
        # "A|B" means either record satisfies the item
        have = [e for e in spec["evidence"] if any(alt in eligible for alt in e.split("|"))]
        miss = [e for e in spec["evidence"] if e not in have]
        missing_any |= not have
        lines.append(f"| {area} | {spec['weight']} | {len(have)}/{len(spec['evidence'])} | {', '.join(miss) or '-'} |")
    lines += ["", "## Records", "", "| Record | Recorded | Route | Label | Key identities |", "|---|---|---|---|---|"]
    for name, doc in records.items():
        ids = "; ".join(f"{k}={v}" for k, v in list(identities(doc["data"]).items())[:4])
        lines.append(f"| `{name}` | {doc['recorded_at']} | {doc.get('route')} | {doc.get('evidence_label')} | {ids} |")
    lines += ["", "Labels: `measured` (you ran it), `demonstrated` (controlled injection), `analyzed` / "
              "`analyzed-recorded-trace` (computed from provided data, not your measurement)."]
    (HERE / "EVIDENCE.md").write_text("\n".join(lines) + "\n")
    print(f"wrote {HERE / 'EVIDENCE.md'} ({len(records)} records)")
    if a.strict and missing_any:
        raise SystemExit("some rubric areas have no evidence")


if __name__ == "__main__":
    main()
