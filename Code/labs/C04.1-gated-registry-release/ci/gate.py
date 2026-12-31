#!/usr/bin/env python3
# Tahakom MLOps course v6.4
"""CI quality gate: exit non-zero to stop the workflow before registration.

    python ci/gate.py --eval build/eval.json --min-f1 0.85 --min-ar-f1 0.85 --margin 0.005
"""
import argparse
import json
import sys
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--eval", default="build/eval.json")
    ap.add_argument("--min-f1", type=float, default=0.85)
    ap.add_argument("--min-ar-f1", type=float, default=0.85)
    ap.add_argument("--margin", type=float, default=0.005, help="non-inferiority margin vs champion")
    a = ap.parse_args()
    ev = json.loads(Path(a.eval).read_text())
    c = ev["candidate"]
    checks = [("macro F1 floor", c["macro_f1"] >= a.min_f1, f"{c['macro_f1']} >= {a.min_f1}"),
              ("Arabic F1 floor", c["ar_macro_f1"] >= a.min_ar_f1, f"{c['ar_macro_f1']} >= {a.min_ar_f1}")]
    if ev.get("champion"):
        lo = ev["delta_vs_champion"]["ci"][0]
        checks.append(("non-inferior to champion", lo >= -a.margin, f"delta CI low {lo} >= -{a.margin}"))
    else:
        checks.append(("non-inferior to champion", True, "no champion yet (first release)"))
    for name, ok, why in checks:
        print(f"{'PASS' if ok else 'FAIL'}  {name:28} {why}")
    passed = all(ok for _, ok, _ in checks)
    print("GATE:", "PASSED" if passed else "FAILED - registration will not run")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
