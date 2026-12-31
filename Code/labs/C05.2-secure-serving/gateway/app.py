# Tahakom MLOps course v6.4
"""Inference gateway: identity, per-model authorization, limits, priority admission, audit.

    GATEWAY_PUBLIC_KEY=keys/public.pem GATEWAY_POLICY=gateway/policy.yaml \
        uvicorn gateway.app:app --port 9000

POST /v1/models/{model}/predict   Authorization: Bearer <JWT>   {"texts": [...]}

Order of checks (cheap and safe first; nothing reaches a model unless all pass):
  1 body size  2 token valid (signature, issuer, audience, expiry)  3 model allowed for the
  tenant in the *token*  4 payload shape  5 tenant rate limit  6 priority admission  7 deadline
The tenant is taken from verified claims only; a client-sent x-tenant-id is ignored
and overwritten. Audit events never contain the token or message text.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import time
import uuid
from contextlib import asynccontextmanager

import httpx
import jwt
import yaml
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from mlopslab.redact import redact

POLICY = yaml.safe_load(open(os.environ.get("GATEWAY_POLICY", "gateway/policy.yaml")))
PUBLIC_KEY = open(os.environ.get("GATEWAY_PUBLIC_KEY", "keys/public.pem")).read()
log = logging.getLogger("gateway.audit")
logging.basicConfig(level=logging.INFO, format="%(message)s")


class TokenBucket:
    def __init__(self, rate: float, burst: float):
        self.rate, self.burst, self.tokens, self.t = rate, burst, burst, time.monotonic()

    def take(self) -> float:
        """Return 0 if allowed, else seconds until a token is available."""
        now = time.monotonic()
        self.tokens = min(self.burst, self.tokens + (now - self.t) * self.rate)
        self.t = now
        if self.tokens >= 1:
            self.tokens -= 1
            return 0.0
        return (1 - self.tokens) / self.rate


buckets = {t: TokenBucket(c["rate_per_s"], c["burst"]) for t, c in POLICY["tenants"].items()}
state = {"inflight": 0}
@asynccontextmanager
async def _lifespan(_app):
    await startup()
    yield


app = FastAPI(title="ICOP inference gateway", lifespan=_lifespan)
client: httpx.AsyncClient | None = None


async def startup() -> None:
    global client
    client = httpx.AsyncClient(limits=httpx.Limits(max_connections=POLICY["admission"]["max_inflight"] + 8))


def audit(**kv) -> None:
    log.info(json.dumps({"ts": round(time.time(), 3), "event": "gateway", "policy_version": POLICY["version"], **kv}))


def deny(status: int, reason: str, ctx: dict, headers: dict | None = None) -> JSONResponse:
    audit(decision="deny", reason=reason, status=status, **ctx)
    return JSONResponse({"error": reason, "request_id": ctx["request_id"]}, status_code=status, headers=headers)


@app.get("/healthz")
def healthz():
    return {"status": "ok", "policy_version": POLICY["version"], "inflight": state["inflight"]}


@app.post("/v1/models/{model}/predict")
async def predict(model: str, request: Request):
    t0 = time.perf_counter()
    lim = POLICY["limits"]
    tp = request.headers.get("traceparent", "")
    ctx = {"request_id": request.headers.get("x-request-id") or uuid.uuid4().hex, "model": model,
           "trace_id": tp.split("-")[1] if tp.count("-") == 3 else None,
           "tenant": None, "client_claimed_tenant": request.headers.get("x-tenant-id")}
    body = await request.body()
    if len(body) > lim["max_body_bytes"]:
        return deny(413, "body too large", ctx)
    auth = request.headers.get("authorization", "")
    if not auth.lower().startswith("bearer "):
        return deny(401, "missing bearer token", ctx, {"WWW-Authenticate": "Bearer"})
    try:
        claims = jwt.decode(auth[7:], PUBLIC_KEY, algorithms=["RS256"], audience=POLICY["audience"],
                            issuer=POLICY["issuer"], options={"require": ["exp", "iat", "sub", "tenant"]})
    except jwt.PyJWTError as exc:
        return deny(401, f"invalid token: {exc.__class__.__name__}", ctx, {"WWW-Authenticate": "Bearer"})
    tenant = claims["tenant"]
    ctx["tenant"], ctx["subject"] = tenant, claims["sub"]
    tcfg = POLICY["tenants"].get(tenant)
    if not tcfg or model not in tcfg["models"] or model not in claims.get("models", []):
        return deny(403, "model not permitted for tenant", ctx)       # before any inference, no output
    try:
        payload = json.loads(body)
        texts = payload.get("texts") or []
    except json.JSONDecodeError:
        return deny(400, "invalid json", ctx)
    if not texts or len(texts) > lim["max_texts"] or any(len(t) > lim["max_chars"] for t in texts):
        return deny(413, f"payload limits: 1..{lim['max_texts']} texts of <= {lim['max_chars']} chars", ctx)
    wait = buckets[tenant].take()
    if wait:
        return deny(429, "tenant rate limit", ctx, {"Retry-After": str(max(1, round(wait)))})
    adm = POLICY["admission"]
    cap = adm["max_inflight"] - (0 if tcfg["tier"] == 1 else adm["reserved_for_tier1"])
    if state["inflight"] >= cap:
        return deny(503, f"overloaded: shedding tier {tcfg['tier']}", ctx, {"Retry-After": "1"})
    deadline = min(float(request.headers.get("x-request-deadline-ms", lim["default_deadline_ms"])), lim["max_deadline_ms"])
    pii = sorted({k for t in texts for k in redact(t)[1]})
    state["inflight"] += 1
    try:
        r = await asyncio.wait_for(client.post(
            f"{POLICY['upstreams'][model]}/v1/predict", content=body,
            headers={"content-type": "application/json", "x-tenant-id": tenant,   # overwrite, never trust client
                     "x-request-id": ctx["request_id"], "x-request-deadline-ms": str(deadline),
                     **({"traceparent": request.headers["traceparent"]} if "traceparent" in request.headers else {})}),
            timeout=deadline / 1000)
        status, out = r.status_code, r.content
        upstream_version = r.headers.get("x-model-version")
    except asyncio.TimeoutError:
        return deny(504, "deadline exceeded", ctx)
    except httpx.HTTPError:
        return deny(502, "upstream unavailable", ctx)
    finally:
        state["inflight"] -= 1
    audit(decision="allow", status=status, tier=tcfg["tier"], n_texts=len(texts), pii_kinds=pii,
          model_version=upstream_version, latency_ms=round((time.perf_counter() - t0) * 1000, 2), **ctx)
    return JSONResponse(json.loads(out), status_code=status,
                        headers={"x-request-id": ctx["request_id"], "x-policy-version": POLICY["version"]})
