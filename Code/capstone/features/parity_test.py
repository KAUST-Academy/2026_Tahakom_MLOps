#!/usr/bin/env python3
# Tahakom MLOps course v6.5
"""Offline/online parity for the capstone feature view (M2 evidence).

    python capstone/features/parity_test.py [--entities 120] [--record] [--lab C02.1]

1. ``feast apply`` the definitions, 2. materialize the online store up to the
check time, 3. read the same entities at the same timestamp through
``get_historical_features`` (point-in-time join, what training sees) and
``get_online_features`` (what serving sees), 4. compare value by value.

A parity failure is a release blocker: training and serving would disagree
about the same customer. The classic causes are a materialization that never
ran (online values stale or missing), a TTL shorter than the snapshot cadence,
and a transformation implemented twice.
"""
from __future__ import annotations

import argparse
import sys
from datetime import timedelta
from pathlib import Path

import numpy as np
import pandas as pd
from feast import FeatureStore

HERE = Path(__file__).resolve().parent
REPO = HERE / "feature_repo"
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(HERE.parents[1] / "src"))
FEATURES = ["msgs_7d", "complaint_share_30d", "ar_share_30d", "last_channel"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--entities", type=int, default=120)
    ap.add_argument("--materialize-lag-days", type=int, default=0,
                    help="materialize only up to N days before the check (demonstrates a stale online store)")
    ap.add_argument("--record", action="store_true")
    ap.add_argument("--lab", default="C02.1", help="evidence folder: C02.1 (lab) or C10.2 (capstone M2)")
    a = ap.parse_args()

    from definitions import customer, customer_activity, customer_daily_source

    table = pd.read_parquet(REPO / "data" / "customer_daily.parquet")
    for f in ("online_store.db", "registry.db"):          # every run starts from an empty online store
        (REPO / "data" / f).unlink(missing_ok=True)
    store = FeatureStore(repo_path=str(REPO))
    store.apply([customer, customer_daily_source, customer_activity])

    check_time = table["event_timestamp"].max() + timedelta(seconds=1)
    end = check_time - timedelta(days=a.materialize_lag_days)
    store.materialize(start_date=(end - timedelta(days=3)).to_pydatetime(), end_date=end.to_pydatetime())

    latest = table[table["event_timestamp"] == table["event_timestamp"].max()]
    ids = sorted(latest["customer_id"].sample(min(a.entities, len(latest)), random_state=0))
    refs = [f"customer_activity:{f}" for f in FEATURES]
    entity_df = pd.DataFrame({"customer_id": ids, "event_timestamp": [check_time] * len(ids)})
    offline = store.get_historical_features(entity_df=entity_df, features=refs).to_df().set_index("customer_id")
    online = pd.DataFrame(store.get_online_features(features=refs, entity_rows=[{"customer_id": i} for i in ids])
                          .to_dict()).set_index("customer_id")

    mismatches = []
    for cid in ids:
        for f in FEATURES:
            o, n = offline.at[cid, f], online.at[cid, f]
            same = (pd.isna(o) and pd.isna(n)) or (
                isinstance(o, (float, np.floating)) and n is not None and abs(float(o) - float(n)) < 1e-6) or o == n
            if not same:
                mismatches.append({"customer_id": cid, "feature": f, "offline": str(o), "online": str(n)})
    result = {"entities": len(ids), "features": FEATURES, "check_time": check_time.isoformat(),
              "mismatches": len(mismatches), "examples": mismatches[:5], "parity": not mismatches,
              "materialized_until": end.isoformat(), "online_store": store.config.online_store.type,
              "feature_view_tags": customer_activity.tags}
    print(f"{'PASS' if not mismatches else 'FAIL'}: {len(ids)} entities x {len(FEATURES)} features, "
          f"{len(mismatches)} mismatches (online store: {result['online_store']})")
    for m in mismatches[:5]:
        print("  ", m)
    if a.record:
        from mlopslab.evidence import record

        record(a.lab, "feature_parity", result, route="cpu")
    return 0 if not mismatches else 1


if __name__ == "__main__":
    raise SystemExit(main())
