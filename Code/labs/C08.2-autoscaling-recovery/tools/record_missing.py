#!/usr/bin/env python3
# Tahakom MLOps course v6.6
"""Record the live missing-metric drill from the output of tools/break_metric.sh.

    tools/break_metric.sh team-a-staging intent-model | tee break.log
    python tools/record_missing.py --log break.log
"""
import argparse
import re
from pathlib import Path

from mlopslab.evidence import record

ap = argparse.ArgumentParser()
ap.add_argument("--log", required=True)
a = ap.parse_args()
text = Path(a.log).read_text()
samples = re.findall(r"(\d\d:\d\d:\d\d) replicas=(\d+)\s+fallback=(\w*)", text)
after = re.search(r"after restore: fallback=(\w*)", text)
record("C08.2", "missing_metric_cluster", {   # not `missing_metric`: that one is the simulator's record
    "behavior": [{"time": t, "replicas": int(r), "fallback": f} for t, r, f in samples],
    "fallback_engaged": any(f == "True" for _, _, f in samples),
    "recovered": bool(after) and after.group(1) != "True"}, route="cluster")
print(f"{len(samples)} samples; fallback engaged: {any(f == 'True' for _, _, f in samples)}")
