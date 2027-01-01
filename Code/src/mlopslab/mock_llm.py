# Tahakom MLOps course v6.6
"""A deterministic OpenAI-compatible chat server for tests and offline rehearsal.

    uvicorn mlopslab.mock_llm:app --port 8000

It streams tokens with a configurable time per token, simulates a prefix cache
(time to first token grows with the *uncached* prompt length), exposes a few
vLLM-style metrics, accepts any model name (so LoRA adapter names work) and can
answer tool-calling requests for the C07.2 agent with a scripted policy. For
the capstone assist path it is grounded: it quotes the policy line of the first
retrieved document in the question's language, so retrieval quality flows into
fact correctness on the CPU route. It is a teaching double, never a benchmark
target or a language model: label any number from it as such.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
import uuid

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, PlainTextResponse, StreamingResponse

MS_PER_TOKEN = float(os.environ.get("MOCK_MS_PER_TOKEN", "8"))
MS_PER_PREFILL_KTOK = float(os.environ.get("MOCK_MS_PER_PREFILL_KTOK", "60"))
app = FastAPI(title="mock OpenAI-compatible LLM")
prefix_cache: set[str] = set()
stats = {"prefix_queries": 0, "prefix_hits": 0, "requests": 0}


def _tokens(text: str) -> int:
    return max(1, int(len(text.split()) / 0.75))


def _prefill_ms(messages: list[dict]) -> float:
    system = "".join(m["content"] for m in messages if m["role"] == "system")
    rest = "".join(str(m.get("content", "")) for m in messages if m["role"] != "system")
    key = hashlib.sha256(system.encode()).hexdigest()
    stats["prefix_queries"] += 1
    uncached = _tokens(rest)
    if key in prefix_cache:
        stats["prefix_hits"] += 1
    else:
        uncached += _tokens(system)
        prefix_cache.add(key)
    return uncached / 1000 * MS_PER_PREFILL_KTOK


_BLOCK = re.compile(r"^\[([^\]\n]+)\]\n(.*?)(?=^\[[^\]\n]+\]\n|\Z)", re.M | re.S)
_POLICY_HEAD = re.compile(r"^## (Policy|السياسة)\s*$", re.M)


def _answer(messages: list[dict]) -> str:
    """Grounded double: quote the policy line of the top-ranked context document in the question's language.

    It reads only what retrieval put in the system prompt and only the first document in the
    question's language, so its fact correctness equals top-1 retrieval precision per language.
    A real model reads all retrieved documents. It is not a language model.
    """
    q = messages[-1].get("content", "") if messages else ""
    system = "".join(m.get("content", "") for m in messages if m.get("role") == "system")
    arabic = sum("\u0600" <= ch <= "\u06ff" for ch in q) > len(q) / 4
    for name, body in _BLOCK.findall(system):
        if name.startswith("ar-" if arabic else "en-"):
            m = _POLICY_HEAD.search(body)
            line = next((x.strip() for x in body[m.end():].splitlines() if x.strip()), "") if m else ""
            if line:
                return ("شكرا لتواصلك. " + line) if arabic else ("Thanks for reaching out. " + line)
    if not system:
        return f"Thanks for reaching out. Based on ICOP policy, here is the answer to: {q[:60]}"
    return "سيتحقق أحد الزملاء من طلبك." if arabic else "A colleague will check this and reply shortly."


@app.get("/metrics")
def metrics():
    return PlainTextResponse(
        f"vllm:prefix_cache_queries_total {stats['prefix_queries']}\n"
        f"vllm:prefix_cache_hits_total {stats['prefix_hits']}\n"
        f"vllm:num_preemptions_total 0\nvllm:kv_cache_usage_perc 0.1\n")


@app.get("/v1/models")
def models():
    return {"data": [{"id": "mock", "object": "model"}]}


@app.post("/v1/chat/completions")
async def chat(request: Request):
    body = await request.json()
    stats["requests"] += 1
    messages = body.get("messages", [])
    await asyncio.sleep(_prefill_ms(messages) / 1000)
    if body.get("tools"):
        from .mock_agent_policy import decide

        msg = decide(messages, body["tools"])
        return JSONResponse({"id": uuid.uuid4().hex, "object": "chat.completion", "model": body.get("model"),
                             "choices": [{"index": 0, "message": msg, "finish_reason":
                                          "tool_calls" if msg.get("tool_calls") else "stop"}],
                             "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}})
    words = _answer(messages).split()[: body.get("max_tokens", 128)]
    if not body.get("stream"):
        await asyncio.sleep(len(words) * MS_PER_TOKEN / 1000)
        return {"id": uuid.uuid4().hex, "object": "chat.completion", "model": body.get("model"),
                "choices": [{"index": 0, "message": {"role": "assistant", "content": " ".join(words)},
                             "finish_reason": "stop"}],
                "usage": {"prompt_tokens": sum(_tokens(m.get("content", "")) for m in messages),
                          "completion_tokens": len(words)}}

    async def gen():
        cid = uuid.uuid4().hex
        for w in words:
            await asyncio.sleep(MS_PER_TOKEN / 1000)
            yield "data: " + json.dumps({"id": cid, "choices": [{"index": 0, "delta": {"content": w + " "}}]}) + "\n\n"
        yield "data: " + json.dumps({"id": cid, "choices": [], "usage": {
            "prompt_tokens": sum(_tokens(m.get("content", "")) for m in messages),
            "completion_tokens": len(words)}}) + "\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream")
