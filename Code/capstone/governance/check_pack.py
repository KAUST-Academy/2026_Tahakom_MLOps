#!/usr/bin/env python3
# Tahakom MLOps course v6.6
"""Check the governance pack is complete (no TODO left) and record it.

    python capstone/governance/check_pack.py --model-card ../docs/model_card.md
"""
import argparse
import re
from pathlib import Path

from mlopslab.data import file_digest
from mlopslab.evidence import record

HERE = Path(__file__).resolve().parent
ap = argparse.ArgumentParser()
ap.add_argument("--model-card", required=True)
a = ap.parse_args()
files = [Path(a.model_card), HERE / "datasheet.md", HERE / "prr.md", HERE / "risk_register.yaml",
         HERE / "owasp_llm_controls.md", HERE / "pdpl_mapping.md", HERE / "ropa.yaml"]
report = {}
for f in files:
    text = f.read_text() if f.exists() else ""
    report[f.name] = {"exists": f.exists(), "todos": len(re.findall(r"\bTODO\b", text)),
                      "digest": file_digest(f) if f.exists() else None}
complete = all(v["exists"] and v["todos"] == 0 for v in report.values())
for k, v in report.items():
    if not v["exists"]:
        hint = ("  <- generate it with labs/C03.2-candidate-evaluation/eval/model_card.py (C03.2 Step 5), fill every TODO, "
                "save it as capstone/docs/model_card.md") if k == Path(a.model_card).name else ""
        print(f"MISSING {k:26} file not found{hint}")
    else:
        print(f"{'OK ' if not v['todos'] else 'TODO'} {k:26} todos={v['todos']}")
record("capstone", "governance_pack", {"files": report, "complete": complete})
print("complete" if complete else "incomplete: a card or datasheet with blanks scores zero")
