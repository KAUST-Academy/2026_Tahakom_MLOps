# Tahakom MLOps course v6.6
"""Reference model server for the intent classifier (ONNX Runtime + FastAPI).

Used from Day 4 to the capstone. It is deliberately small but production-shaped:

  * dynamic micro-batching with max batch size and max wait (Day 5)
  * bounded queue: 503 + Retry-After when full; per-request deadlines -> 504 (Day 5)
  * Prometheus metrics: RED, batch size, queue depth, predicted class, confidence (Day 9)
  * OpenTelemetry spans with W3C traceparent propagation, JSON logs without payloads (Day 9)
  * fault injection for canaries and incidents: latency, errors, wrong answers (Day 9, Day 10)

    MODEL_PATH=artifacts/candidates/baseline/model.onnx MODEL_VERSION=3 \
        uvicorn mlopslab.serve:app --port 8080

Request:  POST /v1/predict {"texts": ["I lost my card"]}  (header x-tenant-id set by the gateway)
Response: {"model": ..., "model_version": ..., "predictions": [{"intent":..., "confidence":...}], "trace_id": ...}
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import random
import time
import uuid
from contextlib import asynccontextmanager

import numpy as np
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from pydantic import BaseModel, Field

from . import INTENTS
from .infer import OnnxIntentModel
from .metrics import softmax
from .redact import redact

cfg = {
    "model_path": os.environ.get("MODEL_PATH", "artifacts/candidates/baseline/model.onnx"),
    "model_name": os.environ.get("MODEL_NAME", "icop-intent"),
    "model_version": os.environ.get("MODEL_VERSION", "dev"),
    "max_batch": int(os.environ.get("MAX_BATCH", "32")),
    "max_wait_ms": float(os.environ.get("MAX_WAIT_MS", "5")),
    "max_queue": int(os.environ.get("MAX_QUEUE", "256")),
    "default_deadline_ms": float(os.environ.get("DEFAULT_DEADLINE_MS", "1000")),
    "max_texts": int(os.environ.get("MAX_TEXTS_PER_REQUEST", "64")),
    "max_chars": int(os.environ.get("MAX_CHARS", "512")),
    "inject_latency_ms": float(os.environ.get("INJECT_LATENCY_MS", "0")),
    "inject_latency_fraction": float(os.environ.get("INJECT_LATENCY_FRACTION", "0")),
    "inject_error_rate": float(os.environ.get("INJECT_ERROR_RATE", "0")),
    "inject_wrong_rate": float(os.environ.get("INJECT_WRONG_RATE", "0")),
    "threads": int(os.environ.get("ORT_THREADS", "0")),
}

LAT = Histogram("intent_request_seconds", "End-to-end request latency", ["route", "code", "model_version"],
                buckets=(0.005, 0.01, 0.025, 0.05, 0.075, 0.1, 0.15, 0.2, 0.3, 0.5, 1, 2, 5))
REQS = Counter("intent_requests_total", "Requests", ["route", "code", "model_version"])
BATCH = Histogram("intent_batch_size", "Texts per executed batch", buckets=(1, 2, 4, 8, 16, 32, 64, 128))
INFER = Histogram("intent_inference_seconds", "Model execution time per batch",
                  buckets=(0.001, 0.0025, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25))
QDEPTH = Gauge("intent_queue_depth", "Texts waiting for a batch")
INFLIGHT = Gauge("intent_inflight_requests", "Requests being handled")
PRED = Counter("intent_predictions_total", "Predicted class", ["intent", "model_version"])
CONF = Histogram("intent_prediction_confidence", "Top-1 confidence", ["model_version"],
                 buckets=(0.2, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95, 0.99))
INFO = Gauge("intent_model_info", "Loaded model identity", ["model", "model_version", "digest"])

log = logging.getLogger("intent")
logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"), format="%(message)s")


def jlog(**kv):
    log.info(json.dumps({"ts": round(time.time(), 3), **kv}, ensure_ascii=False))


# ---- tracing (no-op unless OTEL_EXPORTER_OTLP_ENDPOINT is set) -----------------
def _tracer():
    from opentelemetry import trace
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    if os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT") and not isinstance(trace.get_tracer_provider(), TracerProvider):
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

        tp = TracerProvider(resource=Resource.create({"service.name": os.environ.get("OTEL_SERVICE_NAME", "intent-model"),
                                                      "service.version": cfg["model_version"]}))
        tp.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
        trace.set_tracer_provider(tp)
    return trace.get_tracer("mlopslab.serve")


TRACER = _tracer()


class PredictIn(BaseModel):
    texts: list[str] = Field(default_factory=list)
    text: str | None = None


class Batcher:
    """Collect concurrent requests into one model call (the core of dynamic batching)."""

    def __init__(self, model: OnnxIntentModel):
        self.model = model
        self.q: asyncio.Queue = asyncio.Queue()
        self.pending = 0

    async def submit(self, texts: list[str], deadline: float):
        if self.pending + len(texts) > cfg["max_queue"]:
            raise HTTPException(503, detail="queue full", headers={"Retry-After": "1"})
        fut = asyncio.get_running_loop().create_future()
        self.pending += len(texts)
        QDEPTH.set(self.pending)
        await self.q.put((texts, deadline, fut))
        return await fut

    async def run(self):
        while True:
            items = [await self.q.get()]
            size = len(items[0][0])
            t_end = time.perf_counter() + cfg["max_wait_ms"] / 1000
            while size < cfg["max_batch"]:
                timeout = t_end - time.perf_counter()
                if timeout <= 0:
                    break
                try:
                    nxt = await asyncio.wait_for(self.q.get(), timeout)
                except asyncio.TimeoutError:
                    break
                items.append(nxt)
                size += len(nxt[0])
            now = time.perf_counter()
            live = []
            for texts, deadline, fut in items:
                self.pending -= len(texts)
                if fut.done():         # caller already gave up (deadline/disconnect): skip the work
                    continue
                if now > deadline:     # expired while queued: do not spend compute on it
                    fut.set_exception(HTTPException(504, detail="deadline exceeded in queue"))
                else:
                    live.append((texts, fut))
            QDEPTH.set(self.pending)
            if not live:
                continue
            flat = [t for texts, _ in live for t in texts]
            t0 = time.perf_counter()
            try:
                logits = await asyncio.to_thread(self.model.logits, flat)
            except Exception as exc:  # noqa: BLE001
                for _, fut in live:
                    if not fut.done():
                        fut.set_exception(exc)
                continue
            INFER.observe(time.perf_counter() - t0)
            BATCH.observe(len(flat))
            probs = softmax(logits)
            i = 0
            for texts, fut in live:
                if not fut.done():     # the caller may have timed out while the batch ran
                    fut.set_result(probs[i:i + len(texts)])
                i += len(texts)


@asynccontextmanager
async def lifespan(app: FastAPI):
    model = OnnxIntentModel(cfg["model_path"], threads=cfg["threads"])
    model.logits(["warm up the session"] * 4)     # first call allocates; keep it out of user latency
    app.state.model = model
    app.state.batcher = Batcher(model)
    app.state.ready = True
    INFO.labels(cfg["model_name"], cfg["model_version"], model.digest).set(1)
    task = asyncio.create_task(app.state.batcher.run())
    jlog(event="model_loaded", model=cfg["model_name"], model_version=cfg["model_version"], digest=model.digest,
         injections={k: v for k, v in cfg.items() if k.startswith("inject") and v})
    yield
    task.cancel()


app = FastAPI(title="ICOP intent model", lifespan=lifespan)


@app.get("/healthz")
def healthz():
    return {"status": "ok"}


@app.get("/readyz")
def readyz(request: Request):
    if not getattr(request.app.state, "ready", False):
        raise HTTPException(503, "loading")
    return {"status": "ready", "model_version": cfg["model_version"], "digest": request.app.state.model.digest}


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/v1/predict")
async def predict(body: PredictIn, request: Request):
    from opentelemetry.propagate import extract

    t0 = time.perf_counter()
    texts = body.texts or ([body.text] if body.text else [])
    request_id = request.headers.get("x-request-id") or uuid.uuid4().hex
    tenant = request.headers.get("x-tenant-id", "unknown")
    deadline_ms = float(request.headers.get("x-request-deadline-ms", cfg["default_deadline_ms"]))
    code, trace_id = 200, None
    INFLIGHT.inc()
    with TRACER.start_as_current_span("predict", context=extract(dict(request.headers))) as span:
        ctx = span.get_span_context()
        trace_id = f"{ctx.trace_id:032x}" if ctx.trace_id else request_id
        span.set_attribute("model.version", cfg["model_version"])
        span.set_attribute("request.texts", len(texts))
        try:
            if not texts:
                raise HTTPException(422, "no texts")
            if len(texts) > cfg["max_texts"] or any(len(t) > cfg["max_chars"] for t in texts):
                raise HTTPException(413, f"max {cfg['max_texts']} texts of {cfg['max_chars']} chars")
            if cfg["inject_error_rate"] and random.random() < cfg["inject_error_rate"]:
                raise HTTPException(500, "injected error")
            if cfg["inject_latency_ms"] and random.random() < cfg["inject_latency_fraction"]:
                await asyncio.sleep(cfg["inject_latency_ms"] / 1000)
            deadline = t0 + deadline_ms / 1000
            probs = await asyncio.wait_for(request.app.state.batcher.submit(texts, deadline),
                                           timeout=max(0.001, deadline - time.perf_counter()))
            out = []
            for p in probs:
                k = int(np.argmax(p))
                if cfg["inject_wrong_rate"] and random.random() < cfg["inject_wrong_rate"]:
                    k = (k + 1) % len(INTENTS)          # fast, error-free and wrong
                PRED.labels(INTENTS[k], cfg["model_version"]).inc()
                CONF.labels(cfg["model_version"]).observe(float(p[k]))
                out.append({"intent": INTENTS[k], "confidence": round(float(p[k]), 4)})
            result = {"model": cfg["model_name"], "model_version": cfg["model_version"], "predictions": out,
                      "request_id": request_id, "trace_id": trace_id}
        except asyncio.TimeoutError:
            code = 504
            result = {"error": "deadline exceeded", "request_id": request_id, "trace_id": trace_id}
        except HTTPException as exc:
            code = exc.status_code
            result = {"error": exc.detail, "request_id": request_id, "trace_id": trace_id}
        finally:
            INFLIGHT.dec()
        elapsed = time.perf_counter() - t0
        span.set_attribute("http.status_code", code)
        LAT.labels("/v1/predict", str(code), cfg["model_version"]).observe(elapsed)
        REQS.labels("/v1/predict", str(code), cfg["model_version"]).inc()
        pii = sorted({k for t in texts for k in redact(t)[1]})
        jlog(event="predict", request_id=request_id, trace_id=trace_id, tenant=tenant, status=code,
             model_version=cfg["model_version"], n_texts=len(texts), chars=sum(map(len, texts)),
             pii_kinds=pii, elapsed_ms=round(elapsed * 1000, 2),
             intents=[p["intent"] for p in result.get("predictions", [])])
    headers = {"x-trace-id": trace_id or "", "x-model-version": cfg["model_version"]}
    if code == 503:
        headers["Retry-After"] = "1"
    return JSONResponse(result, status_code=code, headers=headers)
