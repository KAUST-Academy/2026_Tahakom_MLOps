#!/usr/bin/env python3
# Tahakom MLOps course v6.5
"""Generate the deterministic course fixtures under data/fixtures/.

    python scripts/make_fixtures.py            # writes parquet + manifest
    python scripts/make_fixtures.py --check    # fails if digests drifted

The manifest (data/fixtures/MANIFEST.json) is committed; every team must
reproduce the same content digests. A mismatch means the generator, pandas or
the seed changed, which is exactly the reproducibility failure Day 2 teaches.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mlopslab.data import write_standard_fixtures  # noqa: E402

OUT = ROOT / "data" / "fixtures"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="compare against the committed manifest")
    args = ap.parse_args()

    manifest = write_standard_fixtures(OUT)
    for v in manifest.values():
        v["path"] = str(Path(v["path"]).relative_to(ROOT))
    mpath = OUT / "MANIFEST.json"
    if args.check and mpath.exists():
        committed = json.loads(mpath.read_text())
        bad = [k for k in manifest if committed.get(k, {}).get("content_digest") != manifest[k]["content_digest"]]
        if bad:
            print("fixture digests changed for:", ", ".join(bad))
            return 1
        print("fixtures match the committed manifest")
        return 0
    mpath.write_text(json.dumps(manifest, indent=2))
    for k, v in manifest.items():
        print(f"{k:16} {v['rows']:6d} rows  {v['content_digest'][:19]}...")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
