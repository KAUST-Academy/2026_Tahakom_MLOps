# Tahakom MLOps course v6.4
"""Result tier: durable, idempotent storage of prediction results.

    RESULTS_DB=results.db uvicorn tiers.results:app --port 9301

PUT /results/{request_id} is idempotent: a retried hand-off for the same
request id overwrites with identical content instead of creating a second row.
In the capstone this tier becomes a Kafka consumer writing to the feature/label
store; the contract (contracts/result_record.schema.json) stays the same.
"""
from __future__ import annotations

import json
import os
import sqlite3

from fastapi import FastAPI, HTTPException, Request

DB = os.environ.get("RESULTS_DB", "results.db")
app = FastAPI(title="ICOP result tier")


def con():
    c = sqlite3.connect(DB)
    c.execute("CREATE TABLE IF NOT EXISTS results (request_id TEXT PRIMARY KEY, body TEXT, writes INTEGER DEFAULT 1)")
    return c


@app.put("/results/{request_id}")
async def put(request_id: str, request: Request):
    body = await request.json()
    if body.get("request_id") != request_id:
        raise HTTPException(422, "request_id mismatch")
    c = con()
    c.execute("INSERT INTO results(request_id, body) VALUES(?, ?) "
              "ON CONFLICT(request_id) DO UPDATE SET body=excluded.body, writes=writes+1", (request_id, json.dumps(body)))
    c.commit()
    return {"stored": request_id}


@app.get("/results/{request_id}")
def get(request_id: str):
    row = con().execute("SELECT body, writes FROM results WHERE request_id=?", (request_id,)).fetchone()
    if not row:
        raise HTTPException(404)
    return {**json.loads(row[0]), "writes": row[1]}


@app.get("/stats")
def stats():
    c = con()
    n, dup = c.execute("SELECT count(*), coalesce(sum(writes - 1), 0) FROM results").fetchone()
    return {"rows": n, "duplicate_writes_absorbed": dup}
