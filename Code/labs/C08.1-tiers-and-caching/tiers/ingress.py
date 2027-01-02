# Tahakom MLOps course v6.7
"""Ingress tier: validate, look up the cache, call the prediction tier, hand off results.

    PREDICTOR_URL=http://localhost:8080 RESULTS_URL=http://localhost:9301 \
        uvicorn tiers.ingress:app --port 9300

The prediction tier is replaceable by configuration (PREDICTOR_KIND=ref|triton):
the ingress depends on the contract in contracts/prediction.schema.json, not on
an implementation. Failure handling is explicit:
  * one bounded retry on connection errors, inside the request deadline
  * a circuit breaker: after 5 consecutive predictor failures, fail fast with 503 for 10 s
  * while the predictor is down, cached answers for the last serving version are still returned
    (marked degraded); anything not cached fails fast
  * result hand-off is fire-and-forget with an idempotent PUT keyed by request id
"""
from __future__ import annotations

import asyncio
import json
import os
import time
import uuid
from contextlib import asynccontextmanager

import httpx
import numpy as np
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from mlopslab import INTENTS

from .cache import cache_key, make_cache

PREDICTOR = os.environ.get("PREDICTOR_URL", "http://localhost:8080")
KIND = os.environ.get("PREDICTOR_KIND", "ref")
RESULTS = os.environ.get("RESULTS_URL", "")
MODEL = os.environ.get("MODEL_NAME", "icop-intent")
DEADLINE_MS = float(os.environ.get("DEADLINE_MS", "500"))
CACHE_ENABLED = os.environ.get("CACHE", "on") == "on"

cache = make_cache()
breaker = {"failures": 0, "open_until": 0.0}
stats = {"hits": 0, "misses": 0, "upstream_calls": 0, "breaker_rejections": 0, "retries": 0}
@asynccontextmanager
async def _lifespan(_app):
    await startup()
    yield


app = FastAPI(title="ICOP ingress tier", lifespan=_lifespan)
client: httpx.AsyncClient | None = None
current_version = {"v": None, "checked": 0.0}


async def startup():
    global client
    client = httpx.AsyncClient(timeout=DEADLINE_MS / 1000)


async def model_version() -> str:
    """Ask the prediction tier which version it serves (cached for 2 s)."""
    if time.time() - current_version["checked"] > 2:
        if KIND == "triton":
            r = await client.get(f"{PREDICTOR}/v2/models/icop_intent_onnx")
            current_version["v"] = str(max(map(int, r.json().get("versions", ["0"]))))
        else:
            current_version["v"] = (await client.get(f"{PREDICTOR}/readyz")).json()["model_version"]
        current_version["checked"] = time.time()
    return current_version["v"]


async def predict_upstream(texts: list[str]) -> list[dict]:
    if KIND == "triton":
        body = {"inputs": [{"name": "TEXT", "shape": [len(texts), 1], "datatype": "BYTES", "data": texts}]}
        r = await client.post(f"{PREDICTOR}/v2/models/icop_intent/infer", json=body)
        r.raise_for_status()
        out = r.json()["outputs"][0]
        logits = np.asarray(out["data"], dtype=np.float32).reshape(out["shape"])
        p = np.exp(logits - logits.max(1, keepdims=True))
        p /= p.sum(1, keepdims=True)
        return [{"intent": INTENTS[int(x.argmax())], "confidence": round(float(x.max()), 4)} for x in p]
    r = await client.post(f"{PREDICTOR}/v1/predict", json={"texts": texts})
    r.raise_for_status()
    return r.json()["predictions"]


@app.get("/stats")
def get_stats():
    total = stats["hits"] + stats["misses"]
    return {**stats, "hit_rate": round(stats["hits"] / total, 4) if total else 0.0, "cache": CACHE_ENABLED,
            "breaker_open": time.time() < breaker["open_until"]}


@app.post("/v1/intent")
async def intent(request: Request):
    t0 = time.perf_counter()
    body = await request.json()
    texts = body.get("texts") or []
    if not texts or len(texts) > 32 or any(not t or len(t) > 512 for t in texts):
        return JSONResponse({"error": "contract violation: see contracts/ingress_request.schema.json"}, 422)
    rid = request.headers.get("x-request-id") or uuid.uuid4().hex
    degraded = time.time() < breaker["open_until"]
    if not degraded:
        try:
            version = await model_version()
        except httpx.HTTPError:
            degraded = True
            await _fail(rid)
    if degraded:
        # Degraded mode: answer from cache for the last version we saw serving, never call upstream.
        version = current_version["v"]
        hits = cache.get_many([cache_key(MODEL, version, t) for t in texts]) if (CACHE_ENABLED and version) else [None]
        if version and all(h is not None for h in hits):
            stats["hits"] += len(texts)
            stats["degraded_served"] = stats.get("degraded_served", 0) + 1
            return JSONResponse({"request_id": rid, "model_version": version, "predictions": hits, "cache": "hit",
                                 "degraded": True}, headers={"x-degraded": "true"})
        stats["breaker_rejections"] += 1
        return JSONResponse({"error": "prediction tier unavailable", "request_id": rid}, 503, headers={"Retry-After": "5"})
    keys = [cache_key(MODEL, version, t) for t in texts]
    cached = cache.get_many(keys) if CACHE_ENABLED else [None] * len(texts)
    miss_idx = [i for i, c in enumerate(cached) if c is None]
    stats["hits"] += len(texts) - len(miss_idx)
    stats["misses"] += len(miss_idx)
    if miss_idx:
        fresh = None
        for attempt in (1, 2):                                # one bounded retry
            try:
                stats["upstream_calls"] += 1
                fresh = await predict_upstream([texts[i] for i in miss_idx])
                breaker["failures"] = 0
                break
            except httpx.TransportError:      # connect/read errors and timeouts, resets of pooled connections
                if attempt == 2 or (time.perf_counter() - t0) * 1000 > DEADLINE_MS / 2:
                    return await _fail(rid)
                stats["retries"] += 1
            except httpx.HTTPStatusError:
                return await _fail(rid)
        for i, p in zip(miss_idx, fresh):
            cached[i] = p
        if CACHE_ENABLED:
            cache.set_many({keys[i]: cached[i] for i in miss_idx})
    state = "hit" if not miss_idx else ("miss" if len(miss_idx) == len(texts) else "partial")
    record = {"request_id": rid, "model_version": version, "intents": [c["intent"] for c in cached],
              "cache": state, "created_at": time.time()}
    if RESULTS:
        asyncio.create_task(_handoff(record))
    return {"request_id": rid, "model_version": version, "predictions": cached, "cache": state,
            "latency_ms": round((time.perf_counter() - t0) * 1000, 2)}


async def _fail(rid: str):
    breaker["failures"] += 1
    if breaker["failures"] >= 5:
        breaker["open_until"] = time.time() + 10
    return JSONResponse({"error": "prediction tier unavailable", "request_id": rid}, 503, headers={"Retry-After": "5"})


async def _handoff(record: dict) -> None:
    try:
        await client.put(f"{RESULTS}/results/{record['request_id']}", content=json.dumps(record),
                         headers={"content-type": "application/json"})
    except httpx.HTTPError:
        pass       # the result tier is not on the latency path; its own retry/DLQ handles loss (Day 8 Kafka)
