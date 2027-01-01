# Tahakom MLOps course v6.6
"""Tool gateway between agents and business systems (the MCP-gateway role).

    CRM_URL=http://localhost:9101 uvicorn services.tool_gateway:app --port 9102

Controls, in order: agent identity -> tool allowlist for that agent -> argument
policy -> per-task call budget -> forward. Every decision is an audit event with
the task's thread id, so a full task trace can be replayed. The CRM still caps
refund amounts itself: two independent controls, not one.
"""
from __future__ import annotations

import json
import logging
import os
import time
from collections import defaultdict

import httpx
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel

CRM = os.environ.get("CRM_URL", "http://localhost:9101")
POLICY = {
    "agent-assist": {
        "allow": {"get_customer", "get_notes", "create_refund"},
        "max_calls_per_task": 8,
        "args": {"create_refund": {"amount_sar_max": 300}},     # stricter than the CRM's own 500 SAR cap
    },
}
log = logging.getLogger("toolgw")
logging.basicConfig(level=logging.INFO, format="%(message)s")
calls: dict[str, int] = defaultdict(int)
app = FastAPI(title="ICOP tool gateway")


class Call(BaseModel):
    tool: str
    args: dict
    thread_id: str
    call_id: str


def audit(**kv):
    log.info(json.dumps({"ts": round(time.time(), 3), "event": "tool_call", **kv}))


@app.get("/tools")
def tools(x_agent_id: str = Header(...)):
    return {"agent": x_agent_id, "allow": sorted(POLICY.get(x_agent_id, {}).get("allow", []))}


@app.post("/call")
def call(c: Call, x_agent_id: str = Header(...)):
    pol = POLICY.get(x_agent_id)
    ctx = {"agent": x_agent_id, "tool": c.tool, "thread_id": c.thread_id, "call_id": c.call_id}
    if not pol or c.tool not in pol["allow"]:
        audit(decision="deny", reason="tool not allowed for agent", **ctx)
        raise HTTPException(403, f"tool '{c.tool}' is not allowed for {x_agent_id}")
    calls[c.thread_id] += 1
    if calls[c.thread_id] > pol["max_calls_per_task"]:
        audit(decision="deny", reason="call budget exhausted", **ctx)
        raise HTTPException(429, "tool-call budget for this task exhausted")
    cap = pol["args"].get(c.tool, {}).get("amount_sar_max")
    if cap is not None and float(c.args.get("amount_sar", 0)) > cap:
        audit(decision="deny", reason=f"amount above agent cap {cap}", **ctx)
        raise HTTPException(422, f"refunds above {cap} SAR need a human agent")
    with httpx.Client(base_url=CRM, timeout=10) as h:
        if c.tool == "get_customer":
            r = h.get(f"/customers/{c.args['customer_id']}")
        elif c.tool == "get_notes":
            r = h.get(f"/customers/{c.args['customer_id']}/notes")
        elif c.tool == "create_refund":
            # Idempotency key derived from the task and the model's tool-call id: a resumed task that
            # re-executes this step gets the original refund back instead of a second one.
            r = h.post("/refunds", json=c.args, headers={"Idempotency-Key": f"{c.thread_id}:{c.call_id}"})
        else:
            raise HTTPException(501, "not implemented")
    audit(decision="allow", status=r.status_code, **ctx)
    if r.status_code >= 400:
        raise HTTPException(r.status_code, r.json().get("detail", "upstream error"))
    return r.json()
