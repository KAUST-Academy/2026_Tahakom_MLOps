#!/usr/bin/env python3
# Tahakom MLOps course v6.7
"""Copyability check for shell blocks in the repository's Markdown files.

Every ```bash / ```sh / ```shell block must pass `bash -n` as written and must not
contain an unquoted <placeholder> (the shell reads `<x>` as a redirection).
Values a participant supplies are written as "$VARIABLES" and listed in the README.
Usage: python scripts/check_doc_commands.py [paths...]   (default: every *.md)
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BLOCK = re.compile(r"^```(?:bash|sh|shell)\s*\n(.*?)^```", re.M | re.S)
PLACEHOLDER = re.compile(r"<[A-Za-z][^<>\n]*>")


def problems(block: str) -> list[str]:
    out = []
    for i, line in enumerate(block.splitlines(), 1):
        code = line.split(" #")[0] if not line.lstrip().startswith("#") else ""
        bare = re.sub(r'"[^"]*"|\'[^\']*\'', "", code)
        if PLACEHOLDER.search(bare):
            out.append(f"line {i}: unquoted placeholder: {line.strip()[:80]}")
    r = subprocess.run(["bash", "-n"], input=block, text=True, capture_output=True)
    if r.returncode:
        out.append("bash -n: " + r.stderr.strip().splitlines()[0])
    return out


def main(argv: list[str]) -> int:
    files = [Path(a) for a in argv] or sorted(p for p in ROOT.rglob("*.md")
                                             if not any(s in p.parts for s in (".venv", "node_modules", "assets")))
    bad = n = 0
    for f in files:
        for m in BLOCK.finditer(f.read_text(encoding="utf-8")):
            n += 1
            line0 = f.read_text(encoding="utf-8")[: m.start()].count("\n") + 1
            for p in problems(m.group(1)):
                bad += 1
                print(f"{f.relative_to(ROOT)}:{line0}: {p}")
    print(f"checked {n} shell blocks, {bad} problems")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
