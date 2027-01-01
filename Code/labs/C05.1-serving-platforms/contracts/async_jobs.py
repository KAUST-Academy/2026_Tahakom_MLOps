# Tahakom MLOps course v6.5
"""Asynchronous contract: submit now, fetch the result later.

    MODEL_URL=http://localhost:8080 uvicorn contracts.async_jobs:app --port 8090

POST /v1/jobs            {"texts": [...]}  + header Idempotency-Key  -> 202, Location: /v1/jobs/<id>
GET  /v1/jobs/<id>       -> 200 {"status": "queued|running|done|failed", "result": ...}

The same Idempotency-Key returns the same job instead of creating a duplicate
(a retried submit must not double-process). Jobs run on a bounded worker pool
against the online model server; a full queue returns 429 with Retry-After.
State is in memory for the lab; the capstone moves it to Kafka (Day 8).
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import time
import uuid
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Header, HTTPException, Response
from pydantic import BaseModel

MODEL_URL = os.environ.get("MODEL_URL", "http://localhost:8080")
MAX_PENDING = int(os.environ.get("MAX_PENDING_JOBS", "100"))
WORKERS = int(os.environ.get("JOB_WORKERS", "4"))


class JobIn(BaseModel):
    texts: list[str]


jobs: dict[str, dict] = {}
by_key: dict[str, str] = {}
queue: asyncio.Queue = asyncio.Queue()


async def worker() -> None:
    async with httpx.AsyncClient(timeout=30) as client:
        while True:
            job_id = await queue.get()
            job = jobs[job_id]
            job["status"] = "running"
            try:
                r = await client.post(f"{MODEL_URL}/v1/predict", json={"texts": job["texts"]},
                                      headers={"x-request-deadline-ms": "10000"})
                r.raise_for_status()
                job.update(status="done", result=r.json(), finished_at=time.time())
            except Exception as exc:  # noqa: BLE001
                job.update(status="failed", error=str(exc)[:200], finished_at=time.time())
            finally:
                job.pop("texts", None)       # do not keep payloads after processing


@asynccontextmanager
async def _lifespan(_app):
    await start()
    yield


app = FastAPI(title="ICOP async scoring jobs", lifespan=_lifespan)


async def start() -> None:
    for _ in range(WORKERS):
        asyncio.create_task(worker())


@app.post("/v1/jobs", status_code=202)
async def submit(body: JobIn, response: Response, idempotency_key: str | None = Header(default=None)):
    if idempotency_key:
        fingerprint = hashlib.sha256(json.dumps(body.texts).encode()).hexdigest()
        if idempotency_key in by_key:
            existing = jobs[by_key[idempotency_key]]
            if existing["fingerprint"] != fingerprint:
                raise HTTPException(422, "Idempotency-Key reused with a different payload")
            response.headers["Location"] = f"/v1/jobs/{existing['id']}"
            return {"id": existing["id"], "status": existing["status"], "duplicate": True}
    if queue.qsize() >= MAX_PENDING:
        raise HTTPException(429, "too many pending jobs", headers={"Retry-After": "5"})
    job_id = uuid.uuid4().hex
    jobs[job_id] = {"id": job_id, "status": "queued", "texts": body.texts, "submitted_at": time.time(),
                    "fingerprint": hashlib.sha256(json.dumps(body.texts).encode()).hexdigest()}
    if idempotency_key:
        by_key[idempotency_key] = job_id
    await queue.put(job_id)
    response.headers["Location"] = f"/v1/jobs/{job_id}"
    return {"id": job_id, "status": "queued", "duplicate": False}


@app.get("/v1/jobs/{job_id}")
async def get_job(job_id: str):
    job = jobs.get(job_id)
    if not job:
        raise HTTPException(404, "unknown job")
    return {k: v for k, v in job.items() if k not in ("texts", "fingerprint")}
