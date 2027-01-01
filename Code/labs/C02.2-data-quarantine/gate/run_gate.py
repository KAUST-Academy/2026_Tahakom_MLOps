#!/usr/bin/env python3
# Tahakom MLOps course v6.6
"""Validate every landing partition; publish the good ones, quarantine the rest.

    python gate/run_gate.py --root data/work/c022
    python gate/run_gate.py --root data/work/c022 --partition 2026-04-02   # one partition (rerun)

Contract for consumers (training, feature jobs): read ONLY partitions listed in
published/_manifest.json. A partition becomes visible by an atomic rename after
it passed the suite; a failed partition is moved to quarantine/ with a record
and never appears in the manifest. Re-running on an already-published, identical
partition is a no-op. A repaired partition that publishes keeps its quarantine record
(status `published-after-repair`) and any rejected rows as the audit trail. Manifest
paths are relative to --root.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from suite import SUITE_VERSION, validate_partition  # noqa: E402

from mlopslab.data import file_digest  # noqa: E402

FILE = "part-000.parquet"


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def load_manifest(root: Path) -> dict:
    p = root / "published" / "_manifest.json"
    return json.loads(p.read_text()) if p.exists() else {"partitions": {}}


def save_manifest(root: Path, m: dict) -> None:
    p = root / "published" / "_manifest.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(m, indent=2))
    os.replace(tmp, p)                      # readers see the old or the new manifest, never half


def gate_one(root: Path, date: str) -> dict:
    src = root / "landing" / f"date={date}" / FILE
    digest = file_digest(src)
    manifest = load_manifest(root)
    current = manifest["partitions"].get(date)
    if current and current["digest"] == digest:
        return {"date": date, "action": "no-op (already published, identical)", "digest": digest}
    prior = root / "quarantine" / f"date={date}" / "record.json"
    if prior.exists():
        old = json.loads(prior.read_text())
        if old.get("digest") == digest and str(old.get("status", "")).startswith("rejected"):
            # an explicit reject decision stands until upstream resends different data
            return {"date": date, "action": f"no-op (rejected: {old['status']})", "digest": digest}

    df = pd.read_parquet(src)
    result = validate_partition(df, pd.Timestamp(date, tz="UTC"))
    if result["success"]:
        dst_dir = root / "published" / f"date={date}"
        staging = root / "published" / f".staging-{date}"
        shutil.rmtree(staging, ignore_errors=True)
        staging.mkdir(parents=True)
        shutil.copy2(src, staging / FILE)
        shutil.rmtree(dst_dir, ignore_errors=True)
        os.replace(staging, dst_dir)
        manifest["partitions"][date] = {"digest": digest, "rows": len(df), "suite_version": SUITE_VERSION,
                                        "published_at": now(),
                                        "path": str((dst_dir / FILE).relative_to(root))}  # relative to --root
        manifest["updated_at"] = now()
        save_manifest(root, manifest)
        qdir = root / "quarantine" / f"date={date}"
        qrec = qdir / "record.json"
        if qrec.exists():
            # keep the audit trail (record, repair notes, rejected rows); drop only the stale copy
            rec = json.loads(qrec.read_text())
            rec.update({"status": "published-after-repair", "published_digest": digest, "published_at": now()})
            qrec.write_text(json.dumps(rec, indent=2))
            (qdir / FILE).unlink(missing_ok=True)
        return {"date": date, "action": "published", "digest": digest, "rows": len(df)}

    qdir = root / "quarantine" / f"date={date}"
    qdir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, qdir / FILE)
    record = {"date": date, "digest": digest, "rows": len(df), "suite_version": SUITE_VERSION,
              "quarantined_at": now(), "failures": result["failures"], "status": "awaiting-repair"}
    (qdir / "record.json").write_text(json.dumps(record, indent=2))
    return {"date": date, "action": "quarantined", "digest": digest,
            "rules_failed": sorted({f["rule"] for f in result["failures"]})}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="data/work/c022")
    ap.add_argument("--partition")
    a = ap.parse_args()
    root = Path(a.root)
    dates = [a.partition] if a.partition else sorted(p.name.split("=")[1] for p in (root / "landing").glob("date=*"))
    for date in dates:
        out = gate_one(root, date)
        print(json.dumps(out))


if __name__ == "__main__":
    main()
