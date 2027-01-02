#!/usr/bin/env python3
# Tahakom MLOps course v6.7
"""Record C07.1 evidence from bench_llm.py result files.

    python bench/record.py prefix --shared-on r/shared_on.json --shared-off r/shared_off.json \
        --unique-on r/unique_on.json --unique-off r/unique_off.json --engine "vllm v0.x, Qwen3-0.6B, 1x L4"
    # CPU route: --engine "llama.cpp b<build>, Qwen3-0.6B Q4_K_M, CPU"
    python bench/record.py lora --max-loras-4 r/lora4.json --max-loras-1 r/lora1.json --adapters a b c
"""
import argparse
import json
import math
from decimal import Decimal
from pathlib import Path

from mlopslab.evidence import record
from mlopslab.percentiles import nearest_rank


def load_result(p):
    try:
        result = json.loads(Path(p).read_text())
    except (OSError, ValueError) as exc:
        ap.error(f"Cannot read {p}: {exc}. No evidence recorded.")
    if not isinstance(result, dict) or not isinstance(result.get("summary"), dict):
        ap.error(f"Missing benchmark summary in {p}. No evidence recorded.")
    return result


def s(p):
    return load_result(p)["summary"]


def positive_measurement(value):
    return (type(value) in (int, float) and value > 0
            and (type(value) is int or math.isfinite(value)))


def consistent_rate(tokens, seconds, rate):
    """Check whether the rounded duration and rate can yield this token total."""
    # bench_llm rounds wall_s to 0.01 s and aggregate_tok_per_s to 0.1.
    wall = Decimal(str(seconds))
    speed = Decimal(str(rate))
    dt, dr = Decimal("0.005"), Decimal("0.05")
    low = max(0, wall - dt) * max(0, speed - dr)
    high = (wall + dt) * (speed + dr)
    return low <= tokens <= high


def validate_lora(result, flag, adapters):
    summary = result["summary"]

    def reject(message):
        lo.error(f"{flag}: {message}. No evidence recorded.")

    if summary.get("scenario") != "lora":
        reject("summary.scenario must be lora")
    if "run_id" in summary and (not isinstance(summary["run_id"], str) or not summary["run_id"].strip()):
        reject("invalid run_id")
    ok = summary.get("ok")
    if type(ok) is not int or ok < 1:
        reject("summary.ok must be a positive integer")
    rate = summary.get("aggregate_tok_per_s")
    if not positive_measurement(rate):
        reject("summary.aggregate_tok_per_s must be positive and finite")
    total, failed = summary.get("requests"), summary.get("failed")
    if (type(total) is not int or type(failed) is not int or failed < 0
            or total != ok + failed):
        reject("summary.requests must equal ok + failed with nonnegative counts")
    missing = summary.get("ok_without_token_count")
    if type(missing) is not int or missing != 0:
        reject("ok_without_token_count must be zero for measured throughput")
    by_adapter = summary.get("ttft_ms_p95_by_adapter")
    if not isinstance(by_adapter, dict) or set(by_adapter) != adapters or ok < len(adapters):
        reject("ttft_ms_p95_by_adapter must cover exactly the requested adapters")
    for adapter, latency in by_adapter.items():
        if not positive_measurement(latency):
            reject(f"adapter {adapter!r} requires a positive, finite P95 TTFT")
    wall = summary.get("wall_s")
    if not positive_measurement(wall):
        reject("wall_s is required and must be positive and finite")
    rows = result.get("requests")
    if not isinstance(rows, list) or len(rows) != total:
        reject("full request records are required and must match summary.requests")
    latencies = {adapter: [] for adapter in adapters}
    tokens = 0
    for row in rows:
        if not isinstance(row, dict) or type(row.get("completed")) is not bool:
            reject("invalid request record")
        model = row.get("model")
        if not isinstance(model, str) or model not in adapters:
            reject("unexpected adapter in request records")
        status = row.get("status")
        error = row.get("error")
        if type(status) is not int or not (status == 0 or 100 <= status <= 599):
            reject("invalid request HTTP status")
        if row["completed"]:
            if not 200 <= status < 300 or error is not None:
                reject("completed requests require HTTP 2xx and no error")
            count = row.get("output_tokens")
            if type(count) is not int or count < 0:
                reject("missing or invalid output_tokens for successful request")
            tokens += count
            ttft = row.get("ttft_ms")
            if not positive_measurement(ttft):
                reject(f"successful request for {model!r} requires positive, finite ttft_ms")
            duration = row.get("e2e_ms")
            if not positive_measurement(duration) or duration < ttft:
                reject(f"successful request for {model!r} requires finite e2e_ms >= ttft_ms")
            latencies[model].append(ttft)
        elif not isinstance(error, str) or not error.strip():
            reject("incomplete requests require an error reason")
    if sum(map(len, latencies.values())) != ok or not tokens:
        reject("successful requests or token totals contradict summary")
    if not consistent_rate(tokens, wall, rate):
        reject("aggregate_tok_per_s contradicts successful output_tokens and wall_s")
    # bench_llm takes the nearest rank of the same stored, rounded TTFT values.
    for adapter, samples in latencies.items():
        if not samples:
            reject(f"no successful requests for adapter {adapter!r}")
        expected = nearest_rank(samples, 0.95)
        if by_adapter[adapter] != expected:
            reject(f"adapter {adapter!r} P95 TTFT must match the measured {expected} ms")
    # Pool successful requests across adapters, preserving each adapter's sample count.
    overall = nearest_rank((t for samples in latencies.values() for t in samples), 0.95)
    reported = summary.get("ttft_ms_p95")
    if not positive_measurement(reported) or reported != overall:
        reject(f"summary.ttft_ms_p95 must match the overall measured P95 of {overall} ms")
    return summary


ap = argparse.ArgumentParser()
sub = ap.add_subparsers(dest="cmd", required=True)
p = sub.add_parser("prefix")
for k in ("shared-on", "shared-off", "unique-on", "unique-off"):
    p.add_argument(f"--{k}", required=True)
p.add_argument("--engine", required=True)
lo = sub.add_parser("lora")
lo.add_argument("--max-loras-4", required=True)
lo.add_argument("--max-loras-1", required=True)
lo.add_argument("--adapters", nargs="+", required=True)
a = ap.parse_args()
if a.cmd == "prefix":
    d = {k: s(getattr(a, k.replace("-", "_"))) for k in ("shared-on", "shared-off", "unique-on", "unique-off")}
    for label, summary in d.items():
        value = summary.get("ttft_ms_p95") if isinstance(summary, dict) else None
        if (type(value) not in (float, int) or value <= 0 or not math.isfinite(value)
                or summary.get("ok", 1) == 0):
            p.error(f"Insufficient valid measurements for {label}. "
                    "Rerun the benchmark to obtain a positive, finite P95 TTFT. No evidence recorded.")

    def ratio(on, off):
        gain = d[off]["ttft_ms_p95"] / d[on]["ttft_ms_p95"]
        if not math.isfinite(gain):
            p.error(f"Invalid P95 TTFT ratio for {on} and {off}. No evidence recorded.")
        return round(gain, 2)

    out = {"engine": a.engine, "shared_on": d["shared-on"], "shared_off": d["shared-off"],
           "unique_on": d["unique-on"], "unique_off": d["unique-off"],
           "ttft_p95_gain_shared": ratio("shared-on", "shared-off"), "ttft_p95_gain_unique": ratio("unique-on", "unique-off")}
    print(f"caching gain on shared prefixes: {out['ttft_p95_gain_shared']}x, on unique prompts: {out['ttft_p95_gain_unique']}x")
    record("C07.1", "prefix_cache", out)
else:
    adapters = set(a.adapters)
    if len(adapters) != len(a.adapters) or any(not name.strip() for name in adapters):
        lo.error("Provide distinct, nonempty adapter names. No evidence recorded.")
    four, one = load_result(a.max_loras_4), load_result(a.max_loras_1)
    d4 = validate_lora(four, "--max-loras-4", adapters)
    d1 = validate_lora(one, "--max-loras-1", adapters)
    if (Path(a.max_loras_4).samefile(a.max_loras_1) or four == one
            or ("run_id" in d4 and d4["run_id"] == d1.get("run_id"))):
        lo.error("Use separate benchmark runs for the two LoRA settings. No evidence recorded.")
    print(f"aggregate tok/s: max-loras 4 = {d4['aggregate_tok_per_s']}, max-loras 1 = {d1['aggregate_tok_per_s']}")
    record("C07.1", "lora_mix", {"adapters": a.adapters, "max_loras_4": d4, "max_loras_1": d1})
