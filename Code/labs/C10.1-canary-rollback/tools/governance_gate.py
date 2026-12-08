#!/usr/bin/env python3
"""Privacy and governance gate that runs before a canary may start.

    python tools/governance_gate.py --approver "$(whoami)" --record          # PROMOTE or BLOCK, exit 0 / 1

A release is promotable only when four statements are true today, not when a
document says they were true once:

  ropa        the record of processing activities matches the deployed config
              (retention, location, transfers: ``labs/X3-pdpl-compliance/pdpl_check.py``)
  logs        the serving logs you pass with --logs hold no raw personal data
  model_card  the candidate's model card exists and has no TODO left (C03.2)
  dsr         a data subject access request can be answered from the ML stores
              now (``dsr_drill.py access``), with the 30-day response date
  tuple       the Rollout carries the release tuple annotation (image by digest
              from $COURSE_IMAGE, model, config, feature schema) so a rollback
              restores all four

The gate prints the failing statement and the owner who must fix it. It does
not decide whether processing is lawful: the DPO does. It makes sure the
evidence that decision needs exists before traffic moves.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
LAB = HERE.parent
ROOT = LAB.parents[1]
X3 = ROOT / "labs" / "X3-pdpl-compliance"
OWNERS = {"ropa": "DPO delegate + platform owner", "logs": "service owner", "model_card": "model owner",
          "dsr": "data owner", "tuple": "release manager"}


def run(cmd: list[str]) -> tuple[int, str]:
    r = subprocess.run(cmd, cwd=X3, text=True, capture_output=True)
    return r.returncode, r.stdout + r.stderr


def evidence(lab: str, name: str) -> dict:
    p = Path(os.environ.get("MLOPS_EVIDENCE_DIR", ROOT / "evidence")) / lab / f"{name}.json"
    return json.loads(p.read_text())["data"] if p.exists() else {}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model-card", default=str(ROOT / "labs/C03.2-candidate-evaluation/report/model_card.md"))
    ap.add_argument("--customer", default="C0042", help="subject for the access drill")
    ap.add_argument("--logs", nargs="*", default=[])
    ap.add_argument("--rollout", default=str(LAB / "rollouts" / "rollout.yaml"))
    ap.add_argument("--approver", default="")
    ap.add_argument("--record", action="store_true")
    a = ap.parse_args(argv)
    checks = {}

    code, out = run([sys.executable, "pdpl_check.py", *(["--logs", *a.logs] if a.logs else [])])
    pdpl = evidence("X3", "pdpl_check")
    failed = [c for c in pdpl.get("checks", []) if not c["pass"]]
    ropa_fail = [c for c in failed if c["check"] != "logs free of raw PII"]
    checks["ropa"] = {"pass": code in (0, 1) and not ropa_fail and bool(pdpl),
                      "detail": [f"{c['check']}: {c['detail']}" for c in ropa_fail] or "RoPA matches deployment",
                      "readiness": pdpl.get("readiness", [])}
    if a.logs:
        leak = [c for c in failed if c["check"] == "logs free of raw PII"]
        checks["logs"] = {"pass": not leak, "detail": leak[0]["detail"] if leak else f"{len(a.logs)} files clean"}

    card = Path(a.model_card)
    todos = len(re.findall(r"\bTODO\b", card.read_text())) if card.exists() else None
    checks["model_card"] = {"pass": bool(card.exists() and todos == 0),
                            "detail": "missing: run C03.2 Step 5" if todos is None else f"{todos} TODO left"}

    run([sys.executable, "dsr_drill.py", "init"])
    code, out = run([sys.executable, "dsr_drill.py", "access", "--customer", a.customer])
    acc = evidence("X3", "dsr_access")
    stores = acc.get("stores", {})
    checks["dsr"] = {"pass": code == 0 and bool(stores) and bool(acc.get("respond_by")),
                     "detail": {"stores_searched": len(stores), "rows_found": sum(s["rows"] for s in stores.values()),
                                "respond_by": acc.get("respond_by"),
                                "models_trained_with_subject": len(acc.get("models_trained_with_subject", []))}}

    def find(node):
        if isinstance(node, dict):
            if "release.mlops/tuple" in node:
                return node["release.mlops/tuple"]
            node = list(node.values())
        if isinstance(node, list):
            return next((v for v in map(find, node) if v), "")
        return ""

    tuple_ann = find([d for d in yaml.safe_load_all(Path(a.rollout).read_text()) if d])
    # The file carries the placeholder COURSE_IMAGE_DIGEST (the apply step substitutes it): substitute the
    # same way, and refuse a tuple whose image is not a real digest.
    tuple_ann = tuple_ann.replace("COURSE_IMAGE_DIGEST", os.environ.get("COURSE_IMAGE") or "COURSE_IMAGE_DIGEST")
    keys = ("image=", "model=", "config=", "features=")
    real_digest = re.search(r"image=\S+@sha256:[0-9a-f]{64}", tuple_ann) is not None
    checks["tuple"] = {"pass": all(k in tuple_ann for k in keys) and real_digest,
                       "detail": (tuple_ann or "annotation missing")
                       + ("" if real_digest else "  (image is not a digest: export COURSE_IMAGE=...@sha256:... first)")}

    ok = all(c["pass"] for c in checks.values())
    for name, c in checks.items():
        print(f"{'PASS' if c['pass'] else 'FAIL'}  {name:11} {json.dumps(c['detail'], ensure_ascii=False)[:110]}"
              + ("" if c["pass"] else f"   -> owner: {OWNERS[name]}"))
    decision = "PROMOTE" if ok else "BLOCK"
    print(f"\n{decision}: " + ("the canary may start" if ok else "fix the failing statements, then rerun the gate"))
    if a.record:
        from mlopslab.evidence import record

        record("C10.1", "governance_gate", {"checks": checks, "decision": decision,
                                            "approver": a.approver or None, "customer_drill": a.customer},
               route="cpu")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
