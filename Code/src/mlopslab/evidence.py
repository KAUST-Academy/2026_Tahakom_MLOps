# Tahakom MLOps course v6.5
"""Evidence records: the one format every lab hands off.

A lab is graded on what it recorded, not on what it describes. Each call to
``record`` writes ``evidence/<lab>/<name>.json`` with the git commit, the time,
the host and whatever identities and results the lab passes in. ``check``
verifies that a lab's required records exist and carry the required keys
(``evidence/requirements.yaml``).
"""
from __future__ import annotations

import json
import hashlib
from uuid import uuid4
import re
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
    if lab == "C10.1" and name in ("governance_gate", "canary", "release_tuple"):
        key = hashlib.sha256(payload.get("tuple", "unknown").encode()).hexdigest()
        revision = str(payload.get("revision") or payload.get("parent_revision") or "local")
        if name == "governance_gate":
            revision = "candidate-from-" + revision
        run = payload.get("run_id") or uuid4().hex
        if not all(re.fullmatch(r"[a-zA-Z0-9_-]+", x) for x in (doc["route"], revision, run)):
            raise ValueError("Invalid evidence path component")
        archive = out_dir / "history" / doc["route"] / key / revision / run / path.name
        archive.parent.mkdir(parents=True, exist_ok=True)
        with archive.open("x") as f:
            json.dump(doc, f, indent=2, ensure_ascii=False, default=str)
        if name == "governance_gate" and doc["route"] == "cluster":
            _write(out_dir / "history" / "cluster" / key / "latest_gate.json",
                   {"path": str(archive.relative_to(out_dir))})
        # Legacy readers see the last accepted cluster set, never subsequent rehearsals.
        if not (out_dir / "accepted.json").exists() and (name == "governance_gate" or doc["route"] == "cpu"):
            if not path.exists() or json.loads(path.read_text()).get("route") != "cluster":
                _write(path, doc)
            elif doc["route"] == "cluster":
                _write(path, doc)
        return archive
    _write(path, doc)
    return path


def _write(path, obj):
    tmp = path.with_name("." + path.name + "." + uuid4().hex)
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False, default=str))
    tmp.replace(path)


def accept_cluster(canary, release):
    """Publish a coherent evidence set. This is not permission to promote an aborted release."""
    root = EVIDENCE_DIR / "C10.1"
    if canary.parent != release.parent:
        raise ValueError("Mixed evidence runs")
    gate_ref = canary.parents[2] / "latest_gate.json"
    if not gate_ref.exists():
        raise ValueError("No cluster gate for this release. Evidence retained without acceptance.")
    gate = root / json.loads(gate_ref.read_text())["path"]
    paths = {"canary": canary, "release_tuple": release, "governance_gate": gate}
    docs = {k: json.loads(v.read_text()) for k, v in paths.items()}
    data = docs["canary"]["data"]
    check = docs["governance_gate"]["data"]
    if (not data.get("rollout_uid") or not data.get("revision") or not data.get("tuple")
            or check.get("decision") != "PROMOTE" or not data.get("analysis")
            or docs["release_tuple"]["data"].get("revision") != data["revision"]
            or any(d["route"] != "cluster" or d["data"].get("tuple") != data["tuple"]
                   or d["data"].get("rollout_uid") != data["rollout_uid"] for d in docs.values())):
        raise ValueError("Unmatched cluster evidence. Archives retained.")
    index = {k: data[k] for k in ("tuple", "rollout_uid", "revision", "run_id")}
    index.update(route="cluster", records={k: str(v.relative_to(root)) for k, v in paths.items()})
    for k, doc in docs.items():
        _write(root / (k + ".json"), doc)
    _write(root / "accepted.json", index)
    return root / "accepted.json"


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
