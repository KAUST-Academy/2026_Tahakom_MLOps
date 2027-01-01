#!/usr/bin/env python3
# Tahakom MLOps course v6.6
"""Repair a quarantined partition and put it back in landing for a safe rerun.

    python gate/repair.py --root data/work/c022 --partition 2026-04-02 --fix rename:message=text
    python gate/repair.py --root data/work/c022 --partition 2026-04-04 --fix drop-invalid
    python gate/repair.py --root data/work/c022 --partition 2026-04-05 --fix reject   # stale: ask upstream

Every repair writes a repair note into the quarantine record (what changed, how
many rows were dropped, who did it). `drop-invalid` keeps the dropped rows in
quarantine/<date>/rejected.parquet so nothing disappears silently. A `reject`
leaves the partition quarantined: stale data is not repairable downstream.
"""
from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from run_gate import FILE, now  # noqa: E402
from suite import COLUMNS  # noqa: E402

from mlopslab import INTENTS  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="data/work/c022")
    ap.add_argument("--partition", required=True)
    ap.add_argument("--fix", required=True, help="rename:<old>=<new> | drop-invalid | reject")
    ap.add_argument("--by", default=os.environ.get("USER") or getpass.getuser())
    a = ap.parse_args()
    root = Path(a.root)
    qdir = root / "quarantine" / f"date={a.partition}"
    record = json.loads((qdir / "record.json").read_text())
    df = pd.read_parquet(qdir / FILE)
    note = {"fix": a.fix, "by": a.by, "at": now(), "rows_before": len(df)}

    if a.fix.startswith("rename:"):
        old, new = a.fix.split(":", 1)[1].split("=")
        df = df.rename(columns={old: new})
    elif a.fix == "drop-invalid":
        bad = (~df["intent"].isin(INTENTS)) | (~df["channel"].isin(["app", "web", "call_transcript"])) \
            | (df["text"].str.len() > 512)
        df[bad].to_parquet(qdir / "rejected.parquet", index=False)
        df = df[~bad]
        note["rows_dropped"] = int(bad.sum())
    elif a.fix == "reject":
        record["status"] = "rejected-request-upstream-resend"
        record.setdefault("repairs", []).append(note)
        (qdir / "record.json").write_text(json.dumps(record, indent=2))
        print(f"{a.partition}: rejected, stays quarantined; upstream must resend")
        return
    else:
        ap.error("unknown fix")

    missing = [c for c in COLUMNS if c not in df.columns]
    if missing:
        raise SystemExit(f"repair incomplete, still missing {missing}")
    note["rows_after"] = len(df)
    landing = root / "landing" / f"date={a.partition}" / FILE
    tmp = landing.with_suffix(".tmp")
    df[COLUMNS].to_parquet(tmp, index=False)
    os.replace(tmp, landing)
    record["status"] = "repaired-awaiting-rerun"
    record.setdefault("repairs", []).append(note)
    (qdir / "record.json").write_text(json.dumps(record, indent=2))
    print(json.dumps(note))


if __name__ == "__main__":
    main()
