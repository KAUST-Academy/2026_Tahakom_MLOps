#!/usr/bin/env python3
# Tahakom MLOps course v6.6
"""Create six daily landing partitions; three carry injected faults.

    python gate/make_landing.py --root data/work/c022

  date=2026-04-01  good
  date=2026-04-02  SCHEMA failure: upstream renamed `text` to `message`
  date=2026-04-03  good
  date=2026-04-04  RANGE violation: a new channel value, an unknown intent, 3 KB texts
  date=2026-04-05  STALE input: the export job re-sent a 3-week-old file
  date=2026-04-06  good
"""
from __future__ import annotations

import argparse
import shutil
from pathlib import Path

import pandas as pd

from mlopslab.data import SplitSpec, make_split

FAULTS = {"2026-04-02": "schema", "2026-04-04": "range", "2026-04-05": "stale"}


def partition(date: str, seed: int) -> pd.DataFrame:
    start = pd.Timestamp(date, tz="UTC").to_pydatetime()
    return make_split(SplitSpec(n=400, start=start, days=1), seed, id_prefix=f"msg-{date}")


def inject(df: pd.DataFrame, kind: str, date: str) -> pd.DataFrame:
    df = df.copy()
    if kind == "schema":
        return df.rename(columns={"text": "message"})
    if kind == "range":
        df.loc[df.index[:25], "channel"] = "whatsapp"
        df.loc[df.index[25:30], "intent"] = "loan_application"
        df.loc[df.index[30:33], "text"] = df.loc[df.index[30:33], "text"] + " x" * 1500
        return df
    if kind == "stale":
        df["event_time"] = (pd.to_datetime(df["event_time"]) - pd.Timedelta(days=21)).map(lambda t: t.isoformat())
        return df
    raise ValueError(kind)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="data/work/c022")
    a = ap.parse_args()
    root = Path(a.root)
    if (root / ".dvc").exists() or (root / ".git").exists():
        raise SystemExit(f"refusing to wipe {root}: it holds a git/DVC repo (Step 4). "
                         "Delete it by hand if you really want a fresh start "
                         "(and remove data/work/dvc-remote too).")
    shutil.rmtree(root, ignore_errors=True)
    for i, date in enumerate(["2026-04-01", "2026-04-02", "2026-04-03", "2026-04-04", "2026-04-05", "2026-04-06"]):
        df = partition(date, 1000 + i)
        if date in FAULTS:
            df = inject(df, FAULTS[date], date)
        d = root / "landing" / f"date={date}"
        d.mkdir(parents=True)
        df.to_parquet(d / "part-000.parquet", index=False)
        print(f"landing/date={date}  rows={len(df)}  {('FAULT: ' + FAULTS[date]) if date in FAULTS else 'clean'}")


if __name__ == "__main__":
    main()
