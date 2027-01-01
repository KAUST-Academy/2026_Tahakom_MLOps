#!/usr/bin/env python3
# Tahakom MLOps course v6.6
"""Record C04.2 evidence.

    python tools/record.py plan       --plan-text plan.txt --trivy trivy.txt [--offline]
    python tools/record.py admission  --denials denials.txt
    python tools/record.py gitops     --app team-a-intent-staging --self-heal-seconds 118 --rollback-commit <sha>
    python tools/record.py chart      --lint-log lint.txt --schema-failure-log schema_fail.txt
    python tools/record.py supply-chain --image <repo@sha256:...> --trivy trivy-image.txt --sbom sbom.cdx.json \
        --verify verify.json --tamper-exit 10 [--admission-denial denial.txt]
"""
import argparse
import json
import re
from pathlib import Path

from mlopslab.evidence import record


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan")
    p.add_argument("--plan-text", required=True)
    p.add_argument("--trivy", required=True)
    p.add_argument("--offline", action="store_true",
                   help="plan made with fake credentials (starter/terraform/plan-offline), not against an account")
    d = sub.add_parser("admission")
    d.add_argument("--denials", required=True)
    g = sub.add_parser("gitops")
    g.add_argument("--app", required=True)
    g.add_argument("--self-heal-seconds", type=int, required=True)
    g.add_argument("--rollback-commit", required=True)
    c = sub.add_parser("chart")
    c.add_argument("--lint-log", required=True)
    c.add_argument("--schema-failure-log", required=True)
    s = sub.add_parser("supply-chain")
    s.add_argument("--image", required=True)
    s.add_argument("--trivy", required=True)
    s.add_argument("--sbom", required=True)
    s.add_argument("--verify", required=True, help="cosign verify JSON output")
    s.add_argument("--tamper-exit", type=int, required=True, help="exit code of cosign verify on the tampered tag")
    s.add_argument("--admission-denial", help="kubectl output for an unsigned image (cluster route)")
    a = ap.parse_args()

    if a.cmd == "plan":
        text = Path(a.plan_text).read_text()
        summary = re.findall(r"^Plan: .*$", text, re.M) or re.findall(r"No changes\..*", text)
        resources = re.findall(r"^\s+# (\S+) will be (\w+)", text, re.M)
        trivy = Path(a.trivy).read_text()
        record("C04.2", "iac_plan", {"plan_summary": summary[-1] if summary else "unparsed",
                                     "resources": [{"address": r, "action": act} for r, act in resources],
                                     "scanner_findings": re.findall(r"(?:HIGH|CRITICAL): \d+", trivy) or ["none HIGH/CRITICAL"],
                                     "evidence_label": "demonstrated-offline-plan" if a.offline else "measured"})
    elif a.cmd == "admission":
        lines = [x for x in Path(a.denials).read_text().splitlines() if "denied" in x.lower() or "blocked" in x.lower()]
        record("C04.2", "admission", {"denials": lines})
    elif a.cmd == "gitops":
        record("C04.2", "gitops", {"app": a.app, "self_heal_seconds": a.self_heal_seconds,
                                   "rollback": {"method": "git revert", "commit": a.rollback_commit}})
    elif a.cmd == "supply-chain":
        if "@sha256:" not in a.image:
            raise SystemExit("--image must be a digest reference")
        sbom = json.loads(Path(a.sbom).read_text())
        verified = json.loads(Path(a.verify).read_text())
        signed_digest = verified[0]["critical"]["image"]["docker-manifest-digest"] if verified else None
        trivy = Path(a.trivy).read_text()
        crit = re.findall(r"CRITICAL: (\d+)", trivy)
        record("C04.2", "supply_chain", {
            "image": a.image,
            "scan": {"critical_fixable": int(crit[-1]) if crit else 0, "tool": "trivy"},
            "sbom": {"format": sbom.get("bomFormat"), "spec": sbom.get("specVersion"),
                     "components": len(sbom.get("components", []))},
            "signature": {"verified": signed_digest == a.image.split("@", 1)[1], "signed_digest": signed_digest},
            "tamper_rejected": a.tamper_exit != 0,
            "admission_denial": Path(a.admission_denial).read_text().strip()[-300:] if a.admission_denial else None,
        })
    else:
        lint = Path(a.lint_log).read_text()
        fail = Path(a.schema_failure_log).read_text()
        record("C04.2", "chart", {"lint_pass": "0 chart(s) failed" in lint or "1 chart(s) linted, 0 chart(s) failed" in lint,
                                  "schema_failure": fail.strip().splitlines()[-3:]})


if __name__ == "__main__":
    main()
