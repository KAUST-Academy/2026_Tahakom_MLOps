#!/usr/bin/env python3
# Tahakom MLOps course v6.6
"""Data subject request drill: find, report and erase one customer across the ML data stores.

    python dsr_drill.py init                         # copy the stores into data/work/x3 (the drill never edits fixtures)
    python dsr_drill.py access --customer C0042      # what do we hold about this person?
    python dsr_drill.py erase  --customer C0042      # remove it, with before/after digests
    python dsr_drill.py access --customer C0042 --record-as dsr_access_after    # prove it is gone

The PDPL gives data subjects rights of access, correction and destruction,
answered within 30 days (extendable). In an ML platform the hard part is not
the database row: it is the copies. Messages sit in training snapshots, the
label queue and the feature store, and every model trained on a snapshot
that contained them. This drill makes that visible:

  - the access report lists stores and row counts, never message text in the report itself
  - erasure rewrites each store, records digests before and after, and keeps a receipt
  - lineage names the model versions trained on a snapshot that contained the subject;
    the decision for those (retrain at the next cycle, or retrain now) is written down,
    because deleting rows does not remove what a model has learned
"""
from __future__ import annotations

import argparse
import os
import hashlib
import json
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

from mlopslab.data import frame_digest
from mlopslab.evidence import record

ROOT = Path(__file__).resolve().parents[2]
LAKE = Path(os.environ.get("X3_DRILL_DIR", ROOT / "data" / "work" / "x3"))
N_CUSTOMERS = 300
SOURCES = {
    "training_snapshot": (ROOT / "data/fixtures/train.parquet", "message_id"),
    "evaluation_snapshot": (ROOT / "data/fixtures/test.parquet", "message_id"),
    "customer_features": (ROOT / "capstone/features/feature_repo/data/customer_daily.parquet", "customer_id"),
    "label_queue": (ROOT / "capstone/results/label_queue.parquet", "message_id"),
}


def customer_of(message_id: str) -> str:
    """Same mapping as capstone/features/make_customer_features.py."""
    return f"C{int(hashlib.sha256(message_id.encode()).hexdigest(), 16) % N_CUSTOMERS:04d}"


def subject_mask(df: pd.DataFrame, key: str, customer: str) -> pd.Series:
    if key == "customer_id":
        return df["customer_id"] == customer
    return df[key].map(customer_of) == customer


def cmd_init(_a) -> None:
    LAKE.mkdir(parents=True, exist_ok=True)
    for name, (src, _) in SOURCES.items():
        if src.exists():
            shutil.copy(src, LAKE / f"{name}.parquet")
            print(f"copied {name:20} <- {src.relative_to(ROOT)}")
        else:
            print(f"skipped {name:19} (not built yet: {src.relative_to(ROOT)})")
            if name == "customer_features":
                print("  -> build it first, from Code/: python capstone/features/make_customer_features.py ; then init again")


def stores():
    for name, (_, key) in SOURCES.items():
        p = LAKE / f"{name}.parquet"
        if p.exists():
            yield name, key, p


def models_trained_on(digest: str) -> list[dict]:
    out = []
    for meta in sorted((ROOT / "artifacts" / "candidates").glob("*/meta.json")):
        m = json.loads(meta.read_text())
        if m.get("train_digest") == digest:
            out.append({"candidate": m["candidate"], "run_id": m.get("run_id"), "model_id": m.get("model_id")})
    return out


def cmd_access(a) -> dict:
    received = datetime.now(timezone.utc)
    report = {"customer": a.customer, "received": received.isoformat(timespec="seconds"),
              "respond_by": (received + timedelta(days=30)).date().isoformat(), "stores": {}}
    for name, key, p in stores():
        df = pd.read_parquet(p)
        m = subject_mask(df, key, a.customer)
        report["stores"][name] = {"rows": int(m.sum()), "fields": [c for c in df.columns if c != "text"] +
                                  (["text (message content, exported separately)"] if "text" in df.columns else [])}
        if name == "training_snapshot" and m.any():
            report["models_trained_with_subject"] = models_trained_on(frame_digest(pd.read_parquet(SOURCES[name][0])))
    report["stores_missing"] = [n for n in SOURCES if n not in report["stores"]]
    print(json.dumps(report, indent=2))
    record("X3", a.record_as, report, route="cpu")
    return report


def cmd_erase(a) -> None:
    receipt = {"customer": a.customer, "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
               "by": a.by, "stores": {}}
    original_train = pd.read_parquet(SOURCES["training_snapshot"][0])
    affected = models_trained_on(frame_digest(original_train)) if subject_mask(
        original_train, "message_id", a.customer).any() else []
    for name, key, p in stores():
        df = pd.read_parquet(p)
        m = subject_mask(df, key, a.customer)
        before = frame_digest(df)
        kept = df[~m].reset_index(drop=True)
        kept.to_parquet(p, index=False)
        receipt["stores"][name] = {"removed_rows": int(m.sum()), "digest_before": before,
                                   "digest_after": frame_digest(kept)}
        print(f"{name:20} removed {int(m.sum()):4d} rows")
    still = sum(int(subject_mask(pd.read_parquet(p), k, a.customer).sum()) for _, k, p in stores())
    receipt["verified_absent"] = still == 0
    receipt["stores_missing"] = [n for n in SOURCES if n not in receipt["stores"]]
    receipt["complete"] = not receipt["stores_missing"]
    if receipt["stores_missing"]:
        print(f"WARNING: receipt is INCOMPLETE, stores not covered: {receipt['stores_missing']} "
              "(build them, run init again and repeat the erasure)")
    receipt["models_trained_with_subject"] = affected
    receipt["model_decision"] = a.model_decision
    print(f"verified absent: {still == 0}; models trained with this subject: {[m['candidate'] for m in affected]}")
    print(f"model decision recorded: {a.model_decision}")
    record("X3", "dsr_erasure", receipt, route="cpu")


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init")
    acc = sub.add_parser("access")
    acc.add_argument("--customer", required=True)
    acc.add_argument("--record-as", default="dsr_access",
                     help="evidence name; use dsr_access_after for the check after erasure so the first record is kept")
    er = sub.add_parser("erase")
    er.add_argument("--customer", required=True)
    er.add_argument("--by", default="dpo-delegate")
    er.add_argument("--model-decision", default="exclude from the next scheduled retrain (within 30 days); "
                                                "no per-request unlearning", help="what happens to trained models")
    a = ap.parse_args()
    {"init": cmd_init, "access": cmd_access, "erase": cmd_erase}[a.cmd](a)


if __name__ == "__main__":
    main()
