#!/usr/bin/env python3
# Tahakom MLOps course v6.4
"""Record the SLI configuration: recording rules, dashboard, owner and SLO window.

    python tools/record_slis.py --owner team-a-ml-oncall --slo "99.5% of requests < 300 ms over 28 days"
"""
import argparse
import json
from pathlib import Path

import yaml

from mlopslab.data import file_digest
from mlopslab.evidence import record

HERE = Path(__file__).resolve().parents[1]
ap = argparse.ArgumentParser()
ap.add_argument("--owner", required=True)
ap.add_argument("--slo", required=True)
ap.add_argument("--diagnosis", default="", help="your Step 1 diagnosis: service, GPU or dependency bottleneck")
a = ap.parse_args()
if not a.owner.strip():
    ap.error('--owner is empty: name the on-call team (export ONCALL=team-a-ml-oncall)')
rules = yaml.safe_load((HERE / "monitoring/recording-rules.yaml").read_text())
dash = json.loads((HERE / "monitoring/dashboard-intent.json").read_text())
record("C09.1", "slis", {
    "recording_rules": [r["record"] for g in rules["spec"]["groups"] for r in g["rules"]],
    "rules_digest": file_digest(HERE / "monitoring/recording-rules.yaml"),
    "dashboard": {"uid": dash["uid"], "panels": [p["title"] for p in dash["panels"]],
                  "digest": file_digest(HERE / "monitoring/dashboard-intent.json")},
    "owner": a.owner, "slo": a.slo, "diagnosis": a.diagnosis})
print("recorded")
