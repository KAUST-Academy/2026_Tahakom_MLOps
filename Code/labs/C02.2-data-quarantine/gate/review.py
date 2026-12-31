#!/usr/bin/env python3
# Tahakom MLOps course v6.4
"""Record the reviewed publish decision and the evidence for C02.2.

    python gate/review.py --root data/work/c022 --reviewer "Name" --decision approve \
        --rationale "04-02 schema fix verified with upstream; 04-04 dropped 33 rows; 04-05 awaiting resend"
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from run_gate import load_manifest  # noqa: E402
from suite import SUITE_VERSION, export_rules  # noqa: E402

from mlopslab.data import file_digest  # noqa: E402
from mlopslab.evidence import record  # noqa: E402

HERE = Path(__file__).resolve().parents[1]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="data/work/c022")
    ap.add_argument("--reviewer", required=True)
    ap.add_argument("--decision", choices=["approve", "reject"], required=True)
    ap.add_argument("--rationale", required=True)
    a = ap.parse_args()
    root = Path(a.root)

    rules_path = export_rules(HERE / "rules")
    rules = json.loads(rules_path.read_text())
    record("C02.2", "validation_rules", {
        "suite": rules["name"], "version": SUITE_VERSION, "file": str(rules_path.relative_to(HERE)),
        "digest": file_digest(rules_path), "rules": [e["type"] for e in rules["expectations"]],
    })

    quarantined = []
    for rec in sorted((root / "quarantine").glob("date=*/record.json")):
        quarantined.append(json.loads(rec.read_text()))
    record("C02.2", "quarantine", {"partitions": quarantined})

    manifest = load_manifest(root)
    record("C02.2", "publish_decision", {
        "published": manifest["partitions"],
        "quarantined": {q["date"]: q["status"] for q in quarantined if q["date"] not in manifest["partitions"]},
        "reviewer": a.reviewer, "decision": a.decision, "rationale": a.rationale,
        "manifest_digest": file_digest(root / "published" / "_manifest.json"),
    }, route="cpu")
    print(f"published: {sorted(manifest['partitions'])}")
    print(f"still quarantined: {[q['date'] for q in quarantined if q['date'] not in manifest['partitions']]}")


if __name__ == "__main__":
    main()
