#!/usr/bin/env python3
# Tahakom MLOps course v6.4
"""Record the postmortem's structured fields for C09.2.

    python incident/record_postmortem.py --file postmortem.md
"""
import argparse
import re
from pathlib import Path

from mlopslab.evidence import record

ap = argparse.ArgumentParser()
ap.add_argument("--file", required=True)
a = ap.parse_args()
text = Path(a.file).read_text()


def section(name: str) -> str:
    m = re.search(rf"## {name}.*?\n(.*?)(?=\n## |\Z)", text, re.S)
    return m.group(1).strip() if m else ""


actions = [r for r in re.findall(r"^\|(.+)\|$", section("Action items"), re.M) if "---" not in r and "Action" not in r
           and r.replace("|", "").strip()]
record("C09.2", "postmortem", {"impact": section("Impact"), "root_cause": section("Root cause and contributing factors"),
                               "actions": actions, "file": a.file})
print(f"recorded postmortem with {len(actions)} action items")
