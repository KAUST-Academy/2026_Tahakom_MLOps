#!/usr/bin/env python3
# Tahakom MLOps course v6.4
"""Record C07.1 evidence from bench_llm.py result files.

    python bench/record.py prefix --shared-on r/shared_on.json --shared-off r/shared_off.json \
        --unique-on r/unique_on.json --unique-off r/unique_off.json --engine "vllm v0.x, Qwen3-0.6B, 1x L4"
    # CPU route: --engine "llama.cpp b<build>, Qwen3-0.6B Q4_K_M, CPU"
    python bench/record.py lora --max-loras-4 r/lora4.json --max-loras-1 r/lora1.json --adapters a b c
"""
import argparse
import json
from pathlib import Path

from mlopslab.evidence import record


def s(p):
    return json.loads(Path(p).read_text())["summary"]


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
    ratio = lambda x, y: round(d[y]["ttft_ms_p95"] / d[x]["ttft_ms_p95"], 2)  # noqa: E731
    out = {"engine": a.engine, "shared_on": d["shared-on"], "shared_off": d["shared-off"],
           "unique_on": d["unique-on"], "unique_off": d["unique-off"],
           "ttft_p95_gain_shared": ratio("shared-on", "shared-off"), "ttft_p95_gain_unique": ratio("unique-on", "unique-off")}
    print(f"caching gain on shared prefixes: {out['ttft_p95_gain_shared']}x, on unique prompts: {out['ttft_p95_gain_unique']}x")
    record("C07.1", "prefix_cache", out)
else:
    d4, d1 = s(a.max_loras_4), s(a.max_loras_1)
    print(f"aggregate tok/s: max-loras 4 = {d4['aggregate_tok_per_s']}, max-loras 1 = {d1['aggregate_tok_per_s']}")
    record("C07.1", "lora_mix", {"adapters": a.adapters, "max_loras_4": d4, "max_loras_1": d1})
