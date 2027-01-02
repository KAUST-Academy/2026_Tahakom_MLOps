#!/usr/bin/env python3
# Tahakom MLOps course v6.7
"""Privacy and governance gate that runs before a canary may start.

    python tools/governance_gate.py --approver "$APPROVER" --logs "$GATEWAY_LOG" "$MODEL_LOG" --record          # PROMOTE or BLOCK, exit 0 / 1

A release is promotable only when five checks and reviewer identification are true today, not when a
document says they were true once:

  ropa        the record of processing activities matches the deployed config
              (retention, location, transfers: ``labs/X3-pdpl-compliance/pdpl_check.py``)
  logs        the serving logs you pass with --logs hold no raw personal data
  model_card  the candidate's model card has six completed sections (C03.2)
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
import tempfile
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import yaml
from release import validate

HERE = Path(__file__).resolve().parent
LAB = HERE.parent
ROOT = LAB.parents[1]
X3 = ROOT / "labs" / "X3-pdpl-compliance"
OWNERS = {"reviewer": "release manager", "ropa": "DPO delegate + platform owner", "logs": "service owner", "model_card": "model owner",
          "dsr": "data owner", "tuple": "release manager"}


def run(cmd: list[str], **env) -> tuple[int, str]:
    r = subprocess.run(cmd, cwd=X3, env={**os.environ, **env}, text=True, capture_output=True)
    return r.returncode, r.stdout + r.stderr


def evidence(lab: str, name: str) -> dict:
    p = Path(os.environ.get("MLOPS_EVIDENCE_DIR", ROOT / "evidence")) / lab / f"{name}.json"
    return json.loads(p.read_text())["data"] if p.exists() else {}


SECTIONS = ("intended use", "out of scope", "evaluation", "limitations", "training data",
            "ethical and privacy considerations")
STORES = {"training_snapshot", "evaluation_snapshot", "customer_features", "label_queue"}


def card_check(card):
    if not card.is_file():
        return {"pass": False, "detail": "missing: run C03.2 Step 5"}
    text = re.sub(r"<!--.*?-->", "", card.read_text(), flags=re.S)
    sections = {}
    for block in re.split(r"(?m)^##[ \t]+", text)[1:]:
        heading, _, body = block.partition("\n")
        heading = heading.lower().split(" (")[0].strip()
        sections[heading] = body.strip()
    missing = [h for h in SECTIONS if not re.search(r"\w", sections.get(h, ""))
               or re.fullmatch(r"(?i)[\W_]*(?:n/a|none|pending|placeholder)[\W_]*", sections[h])]
    placeholders = re.findall(r"(?i)\b(?:TODO|TBD|FIXME)\b|\{\w+\}", text)
    return {"pass": not missing and not placeholders,
            "detail": {"incomplete_sections": missing, "placeholders": len(placeholders)}}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model-card", default=str(ROOT / "labs/C03.2-candidate-evaluation/report/model_card.md"))
    ap.add_argument("--customer", default="C0042", help="subject for the access drill")
    ap.add_argument("--logs", nargs="*", default=[])
    ap.add_argument("--rollout", default=str(LAB / "rollouts" / "rollout.yaml"))
    ap.add_argument("--approver", default="")
    ap.add_argument("--route", choices=["cluster","cpu"], default="cpu")
    ap.add_argument("--record", action="store_true")
    ap.add_argument("--demo", action="store_true")
    a = ap.parse_args(argv)
    if a.demo and a.record:
        ap.error("Rehearsal cannot record an authorization.")
    if "MLOPS_EVIDENCE_DIR" in os.environ:
        os.environ["MLOPS_EVIDENCE_DIR"] = str(Path(os.environ["MLOPS_EVIDENCE_DIR"]).resolve())
    checks = {"reviewer": {"pass": bool(a.approver.strip()), "detail": a.approver.strip() or "missing reviewer"}}
    try:
        paths = [Path(p).resolve(strict=True) for p in a.logs]
        valid = len(set(paths)) >= 2 and all(p.is_file() and p.read_bytes().strip() for p in paths)
    except OSError:
        valid = False
    a.logs = [str(p) for p in paths] if valid else []
    checks["logs"] = {"pass": False, "detail": "Supply distinct nonempty gateway and model logs."}

    code, out = run([sys.executable, "pdpl_check.py", *(["--logs", *a.logs] if a.logs else [])])
    pdpl = evidence("X3", "pdpl_check")
    failed = [c for c in pdpl.get("checks", []) if not c["pass"]]
    ropa_fail = [c for c in failed if c["check"] != "logs free of raw PII"]
    leaks = [c for c in failed if c["check"] == "logs free of raw PII"]
    report_ok = bool(pdpl.get("checks")) and code == int(bool(failed))
    scanned = bool(a.logs) and any(c["check"] == "logs free of raw PII" for c in pdpl.get("checks", []))
    ropa_ok = report_ok and not ropa_fail
    logs_ok = report_ok and scanned and not leaks
    checks["ropa"] = {"pass": ropa_ok, "detail": "RoPA matches configuration" if ropa_ok else
                      [c["check"] for c in ropa_fail] or "Invalid RoPA report", "readiness": pdpl.get("readiness", [])}
    if scanned:
        checks["logs"] = {"pass": logs_ok, "detail": leaks[0]["detail"] if leaks else
                          (f"{len(a.logs)} files clean" if logs_ok else "Invalid log scan")}
    checks["model_card"] = card_check(Path(a.model_card))
    with tempfile.TemporaryDirectory() as tmp:
        init_code, _ = run([sys.executable, "dsr_drill.py", "init"], X3_DRILL_DIR=tmp)
        code, out = run([sys.executable, "dsr_drill.py", "access", "--customer", a.customer], X3_DRILL_DIR=tmp)
    acc = evidence("X3", "dsr_access") if init_code == code == 0 else {}
    stores = acc.get("stores", {})
    missing = sorted(STORES.difference(stores) | set(acc.get("stores_missing", [])))
    checks["dsr"] = {"pass": not missing and acc.get("customer") == a.customer and bool(acc.get("respond_by")),
                     "detail": {"missing_stores": missing, "stores_searched": len(stores),
                                "rows_found": sum(s["rows"] for s in stores.values()), "respond_by": acc.get("respond_by"),
                                "models_trained_with_subject": len(acc.get("models_trained_with_subject", []))}}

    obj = {}
    try:
        raw = Path(a.rollout).read_text().replace("COURSE_IMAGE_DIGEST", os.environ.get("COURSE_IMAGE") or "COURSE_IMAGE_DIGEST")
        obj, = [d for d in yaml.safe_load_all(raw) if d and d.get("kind") == "Rollout"]
        identity = validate(obj)
        if obj["spec"]["template"]["spec"]["containers"][0]["image"] != os.getenv("COURSE_IMAGE"):
            raise ValueError("image differs from approved COURSE_IMAGE")
        checks["tuple"] = {"pass": True, "detail": identity}
    except (OSError, ValueError, KeyError, IndexError, TypeError, yaml.YAMLError) as exc:
        checks["tuple"] = {"pass": False, "detail": str(exc)}

    ok = all(c["pass"] for c in checks.values())
    for name, c in checks.items():
        print(f"{'PASS' if c['pass'] else 'FAIL'}  {name:11} {json.dumps(c['detail'], ensure_ascii=False)[:110]}"
              + ("" if c["pass"] else f"   -> owner: {OWNERS[name]}"))
    if a.demo:
        print("REHEARSAL ONLY. No release authorized.")
        return 0
    decision = "PROMOTE" if ok else "BLOCK"
    print(f"\n{decision}: " + ("the canary may start" if ok else "fix the failing statements, then rerun the gate"))
    if a.record:
        from mlopslab.evidence import record

        record("C10.1", "governance_gate", {"checks": checks, "decision": decision,
                                            "tuple": checks["tuple"]["detail"] if checks["tuple"]["pass"] else "invalid",
                                            "rollout_uid": obj.get("metadata", {}).get("uid"),
                                            "parent_revision": obj.get("metadata", {}).get("annotations", {}).get("rollout.argoproj.io/revision"),
                                            "approver": a.approver or None, "customer_drill": a.customer},
               route=a.route)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
