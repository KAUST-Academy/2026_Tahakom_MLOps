# Tahakom MLOps course v6.5
"""Feast definitions for the capstone: one entity, one feature view.

Customer activity aggregates are computed daily by ``make_customer_features.py``
from the support-message stream. The classifier itself uses only request-time
features (text, channel); these aggregates feed the routing rules and the
agent desktop ("third contact this week, 60 % of it complaints").
"""
from datetime import timedelta
from pathlib import Path

from feast import Entity, FeatureView, Field, FileSource, ValueType
from feast.types import Float32, Int64, String

HERE = Path(__file__).resolve().parent

customer = Entity(name="customer", join_keys=["customer_id"], value_type=ValueType.STRING,
                  description="ICOP customer (synthetic)")

customer_daily_source = FileSource(
    name="customer_daily",
    path=str(HERE / "data" / "customer_daily.parquet"),
    timestamp_field="event_timestamp",
    created_timestamp_column="created",
)

customer_activity = FeatureView(
    name="customer_activity",
    entities=[customer],
    ttl=timedelta(days=2),          # a value older than two daily snapshots is treated as missing
    schema=[
        Field(name="msgs_7d", dtype=Int64),
        Field(name="complaint_share_30d", dtype=Float32),
        Field(name="ar_share_30d", dtype=Float32),
        Field(name="last_channel", dtype=String),
    ],
    online=True,
    source=customer_daily_source,
    tags={"owner": "team-b", "pii": "none", "version": "v1"},
)
