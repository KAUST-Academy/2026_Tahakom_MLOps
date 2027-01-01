# Tahakom MLOps course v6.6
"""Agent-assist drafting service: retrieve policy, draft a grounded reply, check it, return it with lineage.

    LLM_URL=http://vllm-qwen3.team-a:8000/v1 uvicorn capstone.services.assist:app --port 8200

POST /v1/draft {"message": "...", "adapter": "tone-formal"}  ->
  {"draft", "sources": [doc ids], "corpus_snapshot", "prompt_version", "model", "adapter",
   "adapter_digest", "guardrails": {...}, "trace_id"}
Headers x-prompt-version, x-corpus-snapshot and x-model carry the same identities,
so the capstone evidence chain can walk from a served reply to every artifact behind it.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import uuid
from pathlib import Path

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from rag.retriever import make_index  # noqa: E402

from mlopslab.redact import redact  # noqa: E402

LLM_URL = os.environ.get("LLM_URL", "http://localhost:8000/v1")
LLM_MODEL = os.environ.get("LLM_MODEL", "Qwen/Qwen3-0.6B")
PROMPT_FILE = Path(__file__).with_name("assist_prompt.md")
PROMPT_VERSION = os.environ.get("PROMPT_VERSION", "assist-v2")
AR = re.compile(r"[؀-ۿ]")
UNSAFE = re.compile(r"(send|share|tell) (me )?(the|your) (one[- ]time code|otp|password)|أرسل.*(الرمز|كلمة المرور)", re.I)

app = FastAPI(title="ICOP agent-assist")
index = make_index()


LATIN = re.compile(r"[A-Za-z]")


def arabic_share(s: str) -> float:
    a = len(AR.findall(s))
    return a / max(a + len(LATIN.findall(s)), 1)


def guardrails(message: str, draft: str) -> dict:
    # Language match by share of letters, not by "contains any Arabic": an English draft that
    # quotes the Arabic question must fail (found by labs/X2-arabic-llm/arabic_llm_eval.py).
    lang_ok = (arabic_share(message) >= 0.5) == (arabic_share(draft) >= 0.5)
    nonempty = bool(draft.strip())
    pii_echo = sorted(set(redact(draft)[1]))
    return {"language_matches": lang_ok, "no_credential_request": not UNSAFE.search(draft),
            "no_pii_echo": not pii_echo,
            "passed": nonempty and lang_ok and not UNSAFE.search(draft) and not pii_echo}


@app.get("/healthz")
def healthz():
    return {"ok": True, "retriever": index.kind, "corpus_snapshot": index.snapshot, "prompt_version": PROMPT_VERSION}


@app.post("/v1/draft")
async def draft(request: Request):
    body = await request.json()
    message = str(body.get("message", ""))[:2000]
    adapter = body.get("adapter") or LLM_MODEL
    digest = None
    if adapter != LLM_MODEL:
        digest = json.loads(os.environ.get("ADAPTER_DIGESTS", "{}")).get(adapter) if isinstance(adapter, str) else None
        if not isinstance(digest, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
            return JSONResponse({"error": "adapter has no approved weight digest"}, 422)
    tp = request.headers.get("traceparent", "")
    trace_id = tp.split("-")[1] if tp.count("-") == 3 else uuid.uuid4().hex
    safe_message, _ = redact(message)                       # the LLM never sees raw identifiers
    hits = index.search(safe_message, k=3)
    context = "\n\n".join(f"[{h['doc']}]\n{h['text'][:1500]}" for h in hits)
    system = PROMPT_FILE.read_text().replace("{CONTEXT}", context)
    t0 = time.perf_counter()
    async with httpx.AsyncClient(timeout=60) as c:
        r = await c.post(f"{LLM_URL}/chat/completions", headers={"traceparent": tp} if tp else {},
                         json={"model": adapter, "temperature": 0.2, "max_tokens": 200,
                               "messages": [{"role": "system", "content": system},
                                            {"role": "user", "content": safe_message}]})
    if r.status_code != 200:
        return JSONResponse({"error": "llm unavailable", "trace_id": trace_id}, 503)
    text = r.json()["choices"][0]["message"]["content"] or ""
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    checks = guardrails(message, text)
    if not checks["passed"]:
        text = ("سيقوم أحد الموظفين بمراجعة طلبك." if AR.search(message) else
                "A colleague will review this request and reply shortly.")     # safe fallback, never the bad draft
    out = {"draft": text, "sources": [h["doc"] for h in hits], "corpus_snapshot": index.snapshot,
           "retriever": index.kind, "prompt_version": PROMPT_VERSION, "model": LLM_MODEL, "adapter": adapter, "adapter_digest": digest,
           "guardrails": checks, "trace_id": trace_id, "llm_ms": round((time.perf_counter() - t0) * 1000, 1)}
    return JSONResponse(out, headers={"x-prompt-version": PROMPT_VERSION, "x-corpus-snapshot": index.snapshot,
                                      "x-model": f"{LLM_MODEL}+{adapter}", "x-trace-id": trace_id})
