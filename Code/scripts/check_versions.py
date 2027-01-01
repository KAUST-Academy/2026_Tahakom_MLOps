#!/usr/bin/env python3
# Tahakom MLOps course v6.5
"""Compare platform/versions.env pins with the latest GitHub releases.

Run a week before each delivery (needs internet and optionally GITHUB_TOKEN):

    python scripts/check_versions.py

It only reports; changing a pin is a reviewed pull request that also re-runs
the lab self-tests.
"""
from __future__ import annotations

import json
import os
import re
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LINE = re.compile(r"^(\w+)=(\S+)\s*(?:#\s*([\w.-]+/[\w.-]+))?")


def latest(repo: str) -> str:
    req = urllib.request.Request(f"https://api.github.com/repos/{repo}/releases/latest",
                                 headers={"Accept": "application/vnd.github+json", "User-Agent": "course-version-check"})
    if tok := os.environ.get("GITHUB_TOKEN"):
        req.add_header("Authorization", f"Bearer {tok}")
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.load(r)["tag_name"]


def main() -> int:
    rows = []
    for line in (ROOT / "platform" / "versions.env").read_text().splitlines():
        m = LINE.match(line.strip())
        if not m or not m.group(3):
            continue
        name, pin, repo = m.groups()
        try:
            cur = latest(repo)
        except Exception as exc:  # noqa: BLE001
            cur = f"? ({exc.__class__.__name__})"
        flag = "" if cur.lstrip("v").startswith(pin.lstrip("v")) else "  <-- review"
        rows.append(f"{name:24} pinned {pin:16} latest {cur}{flag}")
    print("\n".join(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
