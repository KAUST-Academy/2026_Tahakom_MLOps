"""Evidence records: the one format every lab hands off.

A lab is graded on what it recorded, not on what it describes. Each call to
``record`` writes ``evidence/<lab>/<name>.json`` with the git commit, the time,
the host and whatever identities and results the lab passes in. ``check``
verifies that a lab's required records exist and carry the required keys
(``evidence/requirements.yaml``).
"""
from __future__ import annotations

import json
import os
import platform
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import yaml

ROOT = Path(os.environ.get("MLOPS_LABS_ROOT", Path(__file__).resolve().parents[2]))
EVIDENCE_DIR = Path(os.environ.get("MLOPS_EVIDENCE_DIR", ROOT / "evidence"))


def git_sha() -> str:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, stderr=subprocess.DEVNULL, text=True
        ).strip()
    except Exception:
        return "no-git"


def record(lab: str, name: str, payload: dict, route: str | None = None) -> Path:
    out_dir = EVIDENCE_DIR / lab
    out_dir.mkdir(parents=True, exist_ok=True)
    doc = {
        "lab": lab,
        "name": name,
        "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "git_sha": git_sha(),
        "host": platform.node(),
        "route": route or os.environ.get("MLOPS_ROUTE", "cpu"),
        "evidence_label": payload.pop("evidence_label", "measured"),
        "data": payload,
    }
    path = out_dir / f"{name}.json"
    path.write_text(json.dumps(doc, indent=2, ensure_ascii=False, default=str))
    return path


def load(lab: str, name: str) -> dict:
    return json.loads((EVIDENCE_DIR / lab / f"{name}.json").read_text())


def check(lab: str, requirements_file: Path | None = None) -> list[str]:
    """Return a list of problems; an empty list means the lab's evidence is complete."""
    req_path = requirements_file or (ROOT / "evidence" / "requirements.yaml")
    reqs = yaml.safe_load(req_path.read_text())[lab]
    problems = []
    for name, keys in reqs.items():
        path = EVIDENCE_DIR / lab / f"{name}.json"
        if not path.exists():
            problems.append(f"missing record {path.relative_to(EVIDENCE_DIR.parent)}")
            continue
        data = json.loads(path.read_text())["data"]
        for key in keys or []:
            if key not in data or data[key] in (None, "", [], {}):
                problems.append(f"{name}: missing or empty '{key}'")
    return problems


if __name__ == "__main__":
    import sys

    lab = sys.argv[1]
    issues = check(lab)
    if issues:
        print(f"{lab}: evidence INCOMPLETE")
        for i in issues:
            print("  -", i)
        sys.exit(1)
    print(f"{lab}: evidence complete")
