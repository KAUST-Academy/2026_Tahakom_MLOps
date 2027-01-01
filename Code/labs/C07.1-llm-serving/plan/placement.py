#!/usr/bin/env python3
# Tahakom MLOps course v6.6
"""Defend an LLM layout from arithmetic before touching a GPU.

    python plan/placement.py                                  # the three worksheet models x three clusters
    python plan/placement.py --models qwen3-0.6b allam-7b --hardware l4x1 l4x4 --max-model-len 8192

For each model and hardware option: weight memory per precision, KV-cache bytes
per token, the tensor-parallel ceiling, KV pool per GPU, concurrent tokens that
fit, a recommended layout and the exact `vllm serve` line. Architecture numbers
come from each model's config.json (re-check them when the model revision changes).
"""
from __future__ import annotations

import argparse
import json
from dataclasses import dataclass

GiB = 1024**3


@dataclass
class Model:
    hf_id: str
    params_b: float            # total parameters (billions)
    layers: int
    heads: int
    kv_heads: int
    head_dim: int
    mla_kv_dim: int = 0        # DeepSeek MLA: latent + rope dims cached per layer (no separate K and V)
    moe_active_b: float = 0.0


MODELS = {
    "qwen3-0.6b": Model("Qwen/Qwen3-0.6B", 0.6, 28, 16, 8, 128),
    "allam-7b": Model("humain-ai/ALLaM-7B-Instruct-preview", 7.0, 32, 32, 32, 128),   # Arabic/English, no GQA
    "qwen3-32b": Model("Qwen/Qwen3-32B", 32.8, 64, 64, 8, 128),
    "llama-3.1-70b": Model("meta-llama/Llama-3.1-70B-Instruct", 70.6, 80, 64, 8, 128),
    "deepseek-v3": Model("deepseek-ai/DeepSeek-V3", 671.0, 61, 128, 128, 128, mla_kv_dim=512 + 64, moe_active_b=37.0),
}


@dataclass
class Hardware:
    name: str
    gpu: str
    mem_gib: float
    gpus_per_node: int
    nodes: int
    fp8: bool
    intra: str
    inter: str


HARDWARE = {
    "l4x1": Hardware("1x L4 24GB", "L4", 24, 1, 1, True, "-", "-"),
    "l4x4": Hardware("4x L4 24GB (PCIe)", "L4", 24, 4, 1, True, "PCIe", "-"),
    "h100x4": Hardware("4x H100 80GB", "H100", 80, 4, 1, True, "NVLink", "-"),
    "a100-40x8": Hardware("8x A100 40GB", "A100", 40, 8, 1, False, "NVLink", "-"),
    "h200x8x2": Hardware("2 nodes x 8x H200 141GB", "H200", 141, 8, 2, True, "NVLink", "InfiniBand/RoCE 400G"),
}
BYTES = {"bf16": 2.0, "fp8": 1.0, "int8-w8a8": 1.0, "int4-awq": 0.5}
UTIL = 0.90                 # --gpu-memory-utilization
RUNTIME_OVERHEAD_GIB = 2.5  # CUDA context, activations, CUDA graphs (rule of thumb; measure)
# KV is computed in bf16; `--kv-cache-dtype fp8` in the serve line roughly doubles the token figures.


def kv_bytes_per_token(m: Model, dtype_bytes: float = 2.0) -> float:
    if m.mla_kv_dim:
        return m.layers * m.mla_kv_dim * dtype_bytes
    return 2 * m.layers * m.kv_heads * m.head_dim * dtype_bytes


def options(m: Model, hw: Hardware, max_len: int, min_seqs: int = 8,
            forced_tp=None, kv_dtype="bf16") -> list[dict]:
    out = []
    total_gpus = hw.gpus_per_node * hw.nodes
    if kv_dtype == "fp8" and not hw.fp8:
        return []
    for prec, b in BYTES.items():
        if prec == "fp8" and not hw.fp8:
            continue                     # no FP8 math on A100/A10G: use W8A8 INT8 or BF16 there
        weights = m.params_b * 1e9 * b
        for tp in [t for t in (1, 2, 4, 8) if t <= hw.gpus_per_node]:
            if (forced_tp and tp != forced_tp) or m.heads % tp:
                continue
            per_gpu_w = weights / tp
            pool = hw.mem_gib * GiB * UTIL - per_gpu_w - RUNTIME_OVERHEAD_GIB * GiB
            if pool <= 0:
                continue
            kv_shards = min(tp, m.kv_heads) if not m.mla_kv_dim else 1     # MLA latent is replicated per rank
            kv_tok_gpu = kv_bytes_per_token(m, 1 if kv_dtype == "fp8" else 2) / kv_shards
            tokens = int(pool / kv_tok_gpu)
            if tokens < max_len * min_seqs:   # a layout that fits the weights but only a few sequences is not a serving layout
                continue
            dp = total_gpus // tp
            out.append({"kv_dtype": kv_dtype, "precision": prec, "tp": tp, "dp": dp, "weights_gib_per_gpu": round(per_gpu_w / GiB, 1),
                        "kv_pool_gib_per_gpu": round(pool / GiB, 1), "kv_kib_per_token_per_gpu": round(kv_tok_gpu / 1024, 1),
                        "max_tokens_per_replica": tokens, "full_len_seqs_per_replica": tokens // max_len,
                        "total_kv_tokens": tokens * dp})
            break                         # smallest TP that fits for this precision
    return out


def recommend(m: Model, hw: Hardware, opts: list[dict]) -> dict | None:
    if not opts:
        return None
    if m.moe_active_b and hw.nodes > 1:
        return {"layout": f"DP{hw.gpus_per_node * hw.nodes} attention + EP{hw.gpus_per_node * hw.nodes} experts",
                "why": "MLA KV is tiny and replicated, so TP buys little; expert parallelism spreads the MoE weights, "
                       "data-parallel attention keeps every rank serving. Never TP across the inter-node fabric.",
                "precision": "fp8"}
    # prefer the lowest-bit precision the hardware runs natively that still leaves KV room, then the smallest TP
    order = ["fp8", "int8-w8a8", "bf16", "int4-awq"]
    best = sorted(opts, key=lambda o: (order.index(o["precision"]), o["tp"]))[0]
    return {"layout": f"TP{best['tp']} x DP{best['dp']}", "precision": best["precision"],
            "why": "smallest TP that fits leaves the most replicas: TP lowers per-user latency, DP raises "
                   "aggregate throughput and KV capacity (and a replica failure loses only 1/DP of capacity)."}


def serve_line(m, hw, rec, max_len, kv_dtype="bf16", checkpoint=None):
    """One command per independent server. Multi-node EP needs coordinated launch."""
    from shlex import quote
    if not rec:
        return "No feasible layout."
    if "EP" in rec["layout"]:
        return "Use a coordinated multi-node EP launch with rank addresses and a shared rendezvous."
    tp = int(rec["layout"].split()[0][2:])
    prec = rec["precision"]
    if prec in ("int8-w8a8", "int4-awq") and not checkpoint:
        return f"Supply --checkpoint for a matching {prec} artifact before launching."
    model = checkpoint if prec in ("int8-w8a8", "int4-awq") else m.hf_id
    quant = {"fp8": "--quantization fp8", "bf16": "--dtype bfloat16",
             "int8-w8a8": "", "int4-awq": "--quantization awq_marlin"}[prec]
    kv = "--kv-cache-dtype fp8" if kv_dtype == "fp8" else "--dtype bfloat16" if prec != "bf16" else ""
    lines = []
    for node in range(hw.nodes):
        lines.append(f"# Node {node + 1}: run each line in its own process and route to all ports")
        for i in range(hw.gpus_per_node // tp):
            devices = ",".join(str(j) for j in range(i*tp, (i+1)*tp))
            lines.append(f"CUDA_VISIBLE_DEVICES={devices} vllm serve {quote(model)} --port {8000+i} "
                         f"--tensor-parallel-size {tp} {quant} {kv} --max-model-len {max_len} "
                         f"--gpu-memory-utilization {UTIL} --enable-prefix-caching")
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="+", default=["qwen3-32b", "llama-3.1-70b", "deepseek-v3"])
    ap.add_argument("--hardware", nargs="+", default=["h100x4", "a100-40x8", "h200x8x2"])
    ap.add_argument("--max-model-len", type=int, default=8192)
    ap.add_argument("--min-seqs", type=int, default=8, help="full-length sequences a replica must hold concurrently")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--record", action="store_true", help="write evidence/C07.1/placement_plan.json")
    ap.add_argument("--tp", type=int, choices=[1, 2, 4, 8])
    ap.add_argument("--kv-cache-dtype", choices=["bf16", "fp8"], default="bf16")
    ap.add_argument("--checkpoint", help="Compatible prequantized checkpoint for a single model")
    a = ap.parse_args()
    if a.max_model_len <= 0 or a.min_seqs <= 0 or (a.checkpoint and len(a.models) != 1):
        ap.error("Use positive length and sequence counts and one model per checkpoint.")
    plan = {}
    for mk in a.models:
        m = MODELS[mk]
        plan[mk] = {"kv_kib_per_token_bf16": round(kv_bytes_per_token(m) / 1024, 1), "hardware": {}}
        if not a.json:
            print(f"\n== {m.hf_id}: {m.params_b}B params, KV {plan[mk]['kv_kib_per_token_bf16']} KiB/token (bf16)")
        for hk in a.hardware:
            hw = HARDWARE[hk]
            opts = options(m, hw, a.max_model_len, a.min_seqs, a.tp, a.kv_cache_dtype)
            rec = recommend(m, hw, opts)
            line = serve_line(m, hw, rec, a.max_model_len, a.kv_cache_dtype, a.checkpoint)
            plan[mk]["hardware"][hk] = {"options": opts, "recommendation": rec, "vllm": line,
                                        "fabric": hw.inter if (rec and "EP" in rec.get("layout", "")) else hw.intra}
            if not a.json:
                print(f"  {hw.name:26} -> {rec['layout'] + ' ' + rec['precision'] if rec else 'does not fit'}")
                for o in opts:
                    print(f"      {o['precision']:9} TP{o['tp']} DP{o['dp']}: weights {o['weights_gib_per_gpu']} GiB/GPU, "
                          f"KV pool {o['kv_pool_gib_per_gpu']} GiB/GPU, {o['max_tokens_per_replica']:,} tokens/replica, "
                          f"{o['full_len_seqs_per_replica']} sequences/replica ({a.kv_cache_dtype} KV)")
                print(line)
    if a.json:
        print(json.dumps(plan, indent=2))
    if a.record:
        from mlopslab.evidence import record

        record("C07.1", "placement_plan", {"evidence_label": "analyzed", "max_model_len": a.max_model_len, "models": plan})


if __name__ == "__main__":
    main()
