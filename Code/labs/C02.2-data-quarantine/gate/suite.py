# Tahakom MLOps course v6.5
"""The versioned validation suite for incoming support-message partitions.

Rules are code, reviewed like code, and exported to rules/suite_<version>.json so
the quarantine record can name exactly which rule version refused a partition.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path

import great_expectations as gx
import pandas as pd

from mlopslab import INTENTS

logging.getLogger("great_expectations").setLevel(logging.ERROR)

SUITE_VERSION = "v1"
COLUMNS = ["message_id", "text", "intent", "lang", "channel", "segment", "event_time"]
FRESHNESS_DAYS = 2      # newest event must be within 2 days of the partition date
MIN_ROWS = 50


def build_suite(partition_date: pd.Timestamp) -> gx.ExpectationSuite:
    e = gx.expectations
    s = gx.ExpectationSuite(name=f"support_messages_{SUITE_VERSION}",
                            meta={"version": SUITE_VERSION, "owner": "data-platform", "freshness_days": FRESHNESS_DAYS})
    # schema
    s.add_expectation(e.ExpectTableColumnsToMatchSet(column_set=COLUMNS, exact_match=True))
    s.add_expectation(e.ExpectTableRowCountToBeBetween(min_value=MIN_ROWS))
    # completeness and identity
    for c in ["message_id", "text", "intent", "lang", "event_ts"]:
        s.add_expectation(e.ExpectColumnValuesToNotBeNull(column=c))
    s.add_expectation(e.ExpectColumnProportionOfUniqueValuesToBeBetween(column="message_id", min_value=1.0))
    # domain and range
    s.add_expectation(e.ExpectColumnValuesToBeInSet(column="intent", value_set=INTENTS))
    s.add_expectation(e.ExpectColumnValuesToBeInSet(column="lang", value_set=["en", "ar"]))
    s.add_expectation(e.ExpectColumnValuesToBeInSet(column="channel", value_set=["app", "web", "call_transcript"]))
    s.add_expectation(e.ExpectColumnValueLengthsToBeBetween(column="text", min_value=2, max_value=512))
    # freshness and time sanity (event_ts is the parsed event_time)
    s.add_expectation(e.ExpectColumnMaxToBeBetween(
        column="event_ts", min_value=partition_date - pd.Timedelta(days=FRESHNESS_DAYS),
        max_value=partition_date + pd.Timedelta(days=1), meta={"rule": "freshness"}))
    return s


def export_rules(out_dir: Path) -> Path:
    gx.get_context(mode="ephemeral")          # GX 1.x builds suites against an active context
    suite = build_suite(pd.Timestamp("2026-01-01", tz="UTC"))
    doc = suite.to_json_dict()
    for exp in doc["expectations"]:
        exp.pop("id", None)
    doc.pop("id", None)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"suite_{SUITE_VERSION}.json"
    path.write_text(json.dumps(doc, indent=2, default=str, ensure_ascii=False))
    return path


def validate_partition(df: pd.DataFrame, partition_date: pd.Timestamp) -> dict:
    """Return {'success': bool, 'failures': [...]} with no raw text in the output."""
    from great_expectations.data_context.types.base import ProgressBarsConfig

    ctx = gx.get_context(mode="ephemeral")
    ctx.variables.progress_bars = ProgressBarsConfig(globally=False)
    df = df.copy()
    if "event_time" in df.columns:
        df["event_ts"] = pd.to_datetime(df["event_time"], utc=True, errors="coerce")
    else:
        df["event_ts"] = pd.NaT
    suite = ctx.suites.add(build_suite(partition_date))
    bd = ctx.data_sources.add_pandas("landing").add_dataframe_asset("p").add_batch_definition_whole_dataframe("all")
    # event_ts is derived, so exclude it from the exact column-set rule
    cols_ok = sorted(c for c in df.columns if c != "event_ts") == sorted(COLUMNS)
    res = bd.get_batch(batch_parameters={"dataframe": df}).validate(suite)
    failures = []
    for r in res.results:
        cfg = r.expectation_config
        kw = cfg.kwargs
        if cfg.type == "expect_table_columns_to_match_set":
            if cols_ok:
                continue
            observed = sorted(c for c in df.columns if c != "event_ts")
            failures.append({"rule": cfg.type, "missing": sorted(set(COLUMNS) - set(observed)),
                             "unexpected": sorted(set(observed) - set(COLUMNS))})
            continue
        if r.success:
            continue
        item = {"rule": cfg.type, "column": kw.get("column")}
        if r.exception_info and r.exception_info.get("raised_exception"):
            item["error"] = "column missing or not evaluable"
        result = r.result or {}
        for k in ("unexpected_count", "unexpected_percent", "observed_value"):
            if k in result:
                item[k] = str(result[k]) if k == "observed_value" else result[k]
        # Values only for categorical columns; free text is never copied into the record.
        if kw.get("column") in ("intent", "lang", "channel"):
            item["sample_unexpected"] = sorted(set(map(str, result.get("partial_unexpected_list", []))))[:5]
        failures.append(item)
    return {"success": not failures, "failures": failures, "suite_version": SUITE_VERSION}
