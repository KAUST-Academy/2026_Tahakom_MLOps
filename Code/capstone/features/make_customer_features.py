#!/usr/bin/env python3
# Tahakom MLOps course v6.7
"""Build the daily customer activity table Feast reads (deterministic).

    python capstone/features/make_customer_features.py

Customer ids are derived from message ids with a hash, so every team gets the
same 300 customers. Snapshots are taken at the end of each day and only use
messages *before* the snapshot time: that is what makes the point-in-time join
in the parity test meaningful (no leakage from the future).
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "feature_repo" / "data" / "customer_daily.parquet"
COMPLAINTS = {"bill_dispute", "transfer_failed", "network_outage", "refund_request"}
N_CUSTOMERS = 300


def customer_of(message_id: str) -> str:
    return f"C{int(hashlib.sha256(message_id.encode()).hexdigest(), 16) % N_CUSTOMERS:04d}"


def main() -> None:
    parts = [pd.read_parquet(ROOT / "data" / "fixtures" / f"{s}.parquet") for s in ("train", "val", "test")]
    df = pd.concat(parts, ignore_index=True)
    df["event_time"] = pd.to_datetime(df["event_time"], utc=True)
    df["customer_id"] = df["message_id"].map(customer_of)
    df["complaint"] = df["intent"].isin(COMPLAINTS).astype(float)
    df["ar"] = (df["lang"] == "ar").astype(float)
    df = df.sort_values("event_time")
    days = pd.date_range(df["event_time"].min().normalize() + pd.Timedelta(days=1),
                         df["event_time"].max().normalize() + pd.Timedelta(days=1), freq="D", tz="UTC")
    rows = []
    for snap in days:
        past = df[df["event_time"] < snap]
        w7 = past[past["event_time"] >= snap - pd.Timedelta(days=7)]
        w30 = past[past["event_time"] >= snap - pd.Timedelta(days=30)]
        if w30.empty:
            continue
        g30 = w30.groupby("customer_id").agg(complaint_share_30d=("complaint", "mean"), ar_share_30d=("ar", "mean"),
                                             last_channel=("channel", "last"))
        g30["msgs_7d"] = w7.groupby("customer_id").size().reindex(g30.index).fillna(0).astype("int64")
        g30["event_timestamp"] = snap - pd.Timedelta(seconds=1)
        g30["created"] = snap
        rows.append(g30.reset_index())
    out = pd.concat(rows, ignore_index=True)
    out[["complaint_share_30d", "ar_share_30d"]] = out[["complaint_share_30d", "ar_share_30d"]].astype("float32")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    out.to_parquet(OUT, index=False)
    print(f"{len(out)} rows, {out['customer_id'].nunique()} customers, "
          f"{out['event_timestamp'].min()} .. {out['event_timestamp'].max()} -> {OUT}")


if __name__ == "__main__":
    main()
