#!/usr/bin/env python3
# Tahakom MLOps course v6.4
"""Streaming benchmark for any OpenAI-compatible server (vLLM, llama-server, TGI, the gateway).

    python bench/bench_llm.py --url http://localhost:8000/v1 --model Qwen/Qwen3-0.6B \
        --scenario shared --requests 100 --concurrency 8 --out results/shared_on.json
    python bench/bench_llm.py ... --scenario unique  --out results/unique_on.json
    python bench/bench_llm.py ... --scenario lora --adapters tone-formal tone-arabic tone-brief --mix 60 30 10

Measures per request: TTFT (first content token), inter-token latency (gaps
between streamed chunks), output tokens/s; per run: aggregate output tokens/s
and goodput (requests that met --slo-ttft-ms and --slo-itl-ms per second).
If the server exposes Prometheus metrics (--metrics-url) the KV-cache usage and
preemption counters are captured before and after.
"""
from __future__ import annotations

import argparse
from mlopslab.percentiles import nearest_rank
import asyncio
import json
import random
import re
import statistics
import time
from pathlib import Path

import httpx

from mlopslab.policy import FACTS

QUESTIONS = [
    "How much is a replacement card?", "My transfer is pending since Sunday, what happens now?",
    "When will my refund arrive?", "Can I still dispute a charge from last month?",
    "How much is roaming in Turkey per day?", "My new SIM is not working yet.",
    "I forgot my password, what should I do?", "There was no internet for two days, do I get anything?",
    "How do I close my line?", "If I upgrade today when does the price change?",
    "كم رسوم التحويل الدولي؟", "متى يصل المبلغ المسترد؟", "كيف أفعل التجوال؟", "نسيت كلمة المرور",
]


def system_prompt(target_tokens: int = 1200, salt: str = "") -> str:
    """Policy-grounded system prompt of roughly target_tokens tokens (about 0.75 words per token)."""
    rules = [f["en"] for f in FACTS.values()] + [f["ar"] for f in FACTS.values()]
    lines, words = [f"You are the ICOP support assistant {salt}. Answer only from these policies:"], 0
    i = 0
    while words < target_tokens * 0.75:
        line = f"Policy {i + 1}: {rules[i % len(rules)]}"
        lines.append(line)
        words += len(line.split())
        i += 1
    return "\n".join(lines)


def exact_prompt(tokenizer, messages, target=1000):
    """Include the chat template and generation prefix in the token count."""
    prefix = messages[0]["content"]
    size = 0
    for _ in range(12):
        messages[0]["content"] = prefix + " ." * size
        rendered = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        count = len(tokenizer.encode(rendered, add_special_tokens=False))
        if count == target:
            return
        size += target - count
        if size < 0:
            break
    raise ValueError("Cannot construct the exact prompt length with this chat template.")


def build_requests(a) -> list[dict]:
    rng = random.Random(0)
    shared = system_prompt(a.prefix_tokens)
    reqs = []
    for i in range(a.requests):
        q = QUESTIONS[i % len(QUESTIONS)]
        if a.scenario == "unique":           # same length, nothing reusable across requests
            sysp = system_prompt(a.prefix_tokens, salt=f"#{i}-{rng.random():.6f}")
        else:
            sysp = shared
        model = a.model
        if a.scenario == "lora":
            model = rng.choices(a.adapters, weights=a.mix)[0]
        reqs.append({"model": model, "messages": [{"role": "system", "content": sysp}, {"role": "user", "content": q}],
                     "max_tokens": a.max_tokens, "temperature": 0, "stream": True,
                     "stream_options": {"include_usage": True}})
    if getattr(a, "acceptance", False):
        from transformers import AutoTokenizer
        tokenizer = AutoTokenizer.from_pretrained(a.tokenizer, local_files_only=True)
        for body in reqs:
            exact_prompt(tokenizer, body["messages"])
    return reqs


async def one(client: httpx.AsyncClient, url: str, body: dict) -> dict:
    t0 = time.perf_counter()
    first, last, gaps, chunks, usage, status = None, None, [], 0, None, 0
    try:
        async with client.stream("POST", f"{url}/chat/completions", json=body) as r:
            status = r.status_code
            async for line in r.aiter_lines():
                if not line.startswith("data: ") or line == "data: [DONE]":
                    continue
                d = json.loads(line[6:])
                if d.get("usage"):
                    usage = d["usage"]
                delta = (d.get("choices") or [{}])[0].get("delta", {})
                if delta.get("content") or delta.get("reasoning_content"):
                    now = time.perf_counter()
                    if first is None:
                        first = now
                    elif last is not None:
                        gaps.append((now - last) * 1000)
                    last = now
                    chunks += 1
    except httpx.HTTPError:
        status = 0
    end = time.perf_counter()
    out_tokens = (usage or {}).get("completion_tokens", chunks)
    return {"status": status, "model": body["model"], "ttft_ms": round((first - t0) * 1000, 2) if first else None,
            "itl_ms_mean": round(statistics.mean(gaps), 2) if gaps else None,
            "itl_ms_p95": nearest_rank(gaps, 0.95),
            "e2e_ms": round((end - t0) * 1000, 2), "output_tokens": out_tokens,
            "prompt_tokens": (usage or {}).get("prompt_tokens"),
            "tok_per_s_user": round(out_tokens / (end - first), 1) if first and end > first else None}


async def scrape(url: str | None) -> dict:
    if not url:
        return {}
    async with httpx.AsyncClient(timeout=5) as c:
        text = (await c.get(url)).text
    keys = ["vllm:kv_cache_usage_perc", "vllm:gpu_cache_usage_perc", "vllm:num_preemptions_total",
            "vllm:prefix_cache_hits_total", "vllm:prefix_cache_queries_total", "vllm:num_requests_waiting",
            # llama-server (started with --metrics)
            "llamacpp:kv_cache_usage_ratio", "llamacpp:prompt_tokens_total", "llamacpp:requests_processing",
            "llamacpp:requests_deferred"]
    out = {}
    for k in keys:
        vals = [float(m) for m in re.findall(rf"^{re.escape(k)}(?:{{[^}}]*}})? ([0-9.eE+-]+)$", text, re.M)]
        if vals:
            out[k] = sum(vals)
    return out


def pct(xs, q):
    return nearest_rank(xs, q)


async def main_async(a) -> dict:
    reqs = build_requests(a)
    before = await scrape(a.metrics_url)
    sem = asyncio.Semaphore(a.concurrency)
    async with httpx.AsyncClient(timeout=300, headers={"Authorization": f"Bearer {a.api_key}"}) as client:
        async def run(body):
            async with sem:
                return await one(client, a.url, body)
        t0 = time.perf_counter()
        results = await asyncio.gather(*[run(b) for b in reqs])
        wall = time.perf_counter() - t0
    after = await scrape(a.metrics_url)
    ok = [r for r in results if r["status"] == 200 and r["ttft_ms"] is not None]
    good = [r for r in ok if r["ttft_ms"] <= a.slo_ttft_ms and (r["itl_ms_p95"] or 0) <= a.slo_itl_ms]
    summary = {"scenario": a.scenario, "concurrency": a.concurrency, "requests": len(results), "ok": len(ok),
               "ttft_ms_p50": pct([r["ttft_ms"] for r in ok], 0.5), "ttft_ms_p95": pct([r["ttft_ms"] for r in ok], 0.95),
               "itl_ms_p95": pct([r["itl_ms_p95"] for r in ok], 0.95),
               "tok_per_s_user_p50": pct([r["tok_per_s_user"] for r in ok], 0.5),
               "aggregate_tok_per_s": round(sum(r["output_tokens"] for r in ok) / wall, 1),
               "goodput_rps": round(len(good) / wall, 3), "slo": {"ttft_ms": a.slo_ttft_ms, "itl_ms": a.slo_itl_ms},
               "wall_s": round(wall, 2), "metrics_before": before, "metrics_after": after}
    if a.scenario == "lora":
        by = {}
        for r in ok:
            by.setdefault(r["model"], []).append(r["ttft_ms"])
        summary["ttft_ms_p95_by_adapter"] = {k: pct(v, 0.95) for k, v in by.items()}
    return {"summary": summary, "requests": results}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:8000/v1")
    ap.add_argument("--model", default="Qwen/Qwen3-0.6B")
    ap.add_argument("--api-key", default="none")
    ap.add_argument("--scenario", choices=["shared", "unique", "lora"], default="shared")
    ap.add_argument("--prefix-tokens", type=int, default=1200)
    ap.add_argument("--requests", type=int, default=100)
    ap.add_argument("--concurrency", type=int, default=8)
    ap.add_argument("--max-tokens", type=int, default=128)
    ap.add_argument("--adapters", nargs="*", default=[])
    ap.add_argument("--mix", type=float, nargs="*", default=[])
    ap.add_argument("--slo-ttft-ms", type=float, default=2000)
    ap.add_argument("--slo-itl-ms", type=float, default=100)
    ap.add_argument("--metrics-url")
    ap.add_argument("--out", required=True)
    ap.add_argument("--acceptance", action="store_true", help="Use eight clients and 1000-token chat prompts")
    ap.add_argument("--tokenizer", help="Local copy of the deployed tokenizer and chat template")
    a = ap.parse_args()
    if a.acceptance:
        if not a.tokenizer or a.concurrency != 8 or a.requests < 8 or a.scenario != "shared":
            ap.error("Use --tokenizer PATH, shared prompts, concurrency 8 and at least eight requests.")
        a.prefix_tokens = 128
        a.slo_ttft_ms = 2000
    if a.scenario == "lora" and (not a.adapters or len(a.adapters) != len(a.mix)):
        ap.error("--scenario lora needs --adapters and a --mix weight per adapter")
    res = asyncio.run(main_async(a))
    if a.acceptance:
        summary = res["summary"]
        lengths_ok = all(r["prompt_tokens"] == 1000 for r in res["requests"])
        summary.update(target_prompt_tokens=1000, lengths_verified=lengths_ok,
                       passed=lengths_ok and summary["ok"] == a.requests and summary["ttft_ms_p95"] <= 2000)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(res, indent=2, ensure_ascii=False))
    print(json.dumps(res["summary"], indent=2, ensure_ascii=False))
    if a.acceptance and not summary["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
