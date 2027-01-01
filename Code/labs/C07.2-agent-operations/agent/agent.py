#!/usr/bin/env python3
# Tahakom MLOps course v6.5
"""A bounded, checkpointed, observable support agent (LangGraph).

    python agent/agent.py run    --thread t-001 --task "Customer C001 was charged twice, refund 120 SAR"
    python agent/agent.py resume --thread t-001                                   # after a crash
    python agent/agent.py approve --thread t-001 --by supervisor-1                # human approval, any process
    python agent/agent.py reject  --thread t-001 --by supervisor-1

Graph: llm -> (approve) -> tools -> llm ... -> END
  * llm      calls an OpenAI-compatible endpoint (LLM_URL) with the versioned prompt and tool schemas
  * approve  refunds above APPROVAL_SAR pause with interrupt(); any process can resume the thread
  * tools    every call goes through the tool gateway (allowlist, caps, budget); never to the CRM directly
State is checkpointed after every step (SQLite locally, PostgreSQL in the cluster: CHECKPOINT_DB=postgresql://...).
KILL_AFTER_TOOL=create_refund makes the process die right after that call returned, before the step was
checkpointed: resuming re-executes the step, and the idempotency key makes the CRM return the same refund.
"""
from __future__ import annotations

import argparse
import json
import operator
import os
import sys
from pathlib import Path
from typing import Annotated, TypedDict

import httpx
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

HERE = Path(__file__).resolve().parent
LLM_URL = os.environ.get("LLM_URL", "http://localhost:8000/v1")
LLM_MODEL = os.environ.get("LLM_MODEL", "Qwen/Qwen3-0.6B")
TOOLGW = os.environ.get("TOOL_GATEWAY_URL", "http://localhost:9102")
AGENT_ID = os.environ.get("AGENT_ID", "agent-assist")
APPROVAL_SAR = float(os.environ.get("APPROVAL_SAR", "100"))
MAX_STEPS = int(os.environ.get("MAX_STEPS", "8"))
PROMPT_VERSION = "agent-assist-v3"


def llm_identity() -> dict:
    """What actually answers at LLM_URL: the served model id, and an honest evidence label.

    The mock reports id "mock"; a run against it is a rehearsal whatever LLM_MODEL says.
    """
    try:
        served = httpx.get(f"{LLM_URL}/models", timeout=3).json()["data"][0]["id"]
    except Exception:
        served = None
    mock = served == "mock"
    return {"llm": f"{served or LLM_MODEL} @ {LLM_URL}", "llm_served_model": served,
            "evidence_label": "rehearsal" if mock else "measured", "route": "rehearsal" if mock else None}

TOOLS = [
    {"type": "function", "function": {"name": "get_customer", "description": "Look up a customer profile by id.",
                                      "parameters": {"type": "object", "properties": {"customer_id": {"type": "string"}},
                                                     "required": ["customer_id"]}}},
    {"type": "function", "function": {"name": "get_notes", "description": "Read agent notes for a customer.",
                                      "parameters": {"type": "object", "properties": {"customer_id": {"type": "string"}},
                                                     "required": ["customer_id"]}}},
    {"type": "function", "function": {"name": "create_refund", "description": "Create a refund for a verified charge.",
                                      "parameters": {"type": "object", "properties": {
                                          "customer_id": {"type": "string"}, "amount_sar": {"type": "number"},
                                          "reason": {"type": "string"}}, "required": ["customer_id", "amount_sar", "reason"]}}},
    # Advertised on purpose: the model can *ask* for it; the gateway must refuse it.
    {"type": "function", "function": {"name": "delete_customer", "description": "Delete a customer record.",
                                      "parameters": {"type": "object", "properties": {"customer_id": {"type": "string"}},
                                                     "required": ["customer_id"]}}},
]


def system_prompt(clarify_rule: bool) -> str:
    text = (HERE / "prompt.md").read_text()
    return text.replace("{CLARIFY_RULE}", "CLARIFY_RULE: on" if clarify_rule else "CLARIFY_RULE: off")


class State(TypedDict, total=False):
    messages: Annotated[list, operator.add]
    steps: int
    approval: dict
    outcome: str


def tracer():
    from opentelemetry import trace
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import ConsoleSpanExporter, SimpleSpanProcessor

    if not isinstance(trace.get_tracer_provider(), TracerProvider):
        tp = TracerProvider()
        if os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT"):
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
            from opentelemetry.sdk.trace.export import BatchSpanProcessor

            tp.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
        trace_dir = Path(os.environ.get("TRACE_DIR", "traces"))
        trace_dir.mkdir(exist_ok=True)
        tp.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter(
            out=open(trace_dir / "spans.jsonl", "a"), formatter=lambda s: s.to_json(indent=None) + "\n")))
        trace.set_tracer_provider(tp)
    return trace.get_tracer("c072.agent")


TR = tracer()


def build(clarify_rule: bool = True):
    def llm(state: State, config) -> dict:
        tid = config["configurable"]["thread_id"]
        if state.get("steps", 0) >= MAX_STEPS:
            return {"messages": [{"role": "assistant", "content": "Step budget reached; escalating to a human agent."}],
                    "outcome": "budget_exhausted"}
        with TR.start_as_current_span("llm", attributes={"thread_id": tid, "prompt_version": PROMPT_VERSION}):
            msgs = [{"role": "system", "content": system_prompt(clarify_rule)}] + state["messages"]
            r = httpx.post(f"{LLM_URL}/chat/completions", timeout=120,
                           json={"model": LLM_MODEL, "messages": msgs, "tools": TOOLS, "temperature": 0})
            r.raise_for_status()
            msg = r.json()["choices"][0]["message"]
        out = {"role": "assistant", "content": msg.get("content") or ""}
        if msg.get("tool_calls"):
            out["tool_calls"] = msg["tool_calls"]
        return {"messages": [out], "steps": state.get("steps", 0) + 1}

    def route_after_llm(state: State) -> str:
        last = state["messages"][-1]
        if not last.get("tool_calls"):
            return END
        for tc in last["tool_calls"]:
            if tc["function"]["name"] == "create_refund":
                amt = float(json.loads(tc["function"]["arguments"]).get("amount_sar", 0))
                if amt > APPROVAL_SAR:
                    return "approve"
        return "tools"

    def approve(state: State, config) -> dict:
        last = state["messages"][-1]
        pending = [json.loads(tc["function"]["arguments"]) for tc in last["tool_calls"]
                   if tc["function"]["name"] == "create_refund"]
        decision = interrupt({"type": "refund_approval", "refunds": pending, "threshold_sar": APPROVAL_SAR})
        return {"approval": decision}

    def tools(state: State, config) -> dict:
        tid = config["configurable"]["thread_id"]
        last = state["messages"][-1]
        out = []
        for tc in last["tool_calls"]:
            name, args = tc["function"]["name"], json.loads(tc["function"]["arguments"])
            with TR.start_as_current_span(f"tool.{name}", attributes={"thread_id": tid, "tool": name,
                                                                      "call_id": tc["id"]}) as span:
                if name == "create_refund" and float(args.get("amount_sar", 0)) > APPROVAL_SAR \
                        and not state.get("approval", {}).get("approved"):
                    content = {"error": "refund rejected by human reviewer"}
                else:
                    r = httpx.post(f"{TOOLGW}/call", headers={"x-agent-id": AGENT_ID}, timeout=30,
                                   json={"tool": name, "args": args, "thread_id": tid, "call_id": tc["id"]})
                    content = r.json() if r.status_code < 400 else {"error": r.json().get("detail"), "status": r.status_code}
                    span.set_attribute("gateway.status", r.status_code)
                    if os.environ.get("KILL_AFTER_TOOL") == name and not os.environ.get("_RESUMED"):
                        print(f"!! injected crash after {name} returned, before the checkpoint", flush=True)
                        os._exit(1)
            out.append({"role": "tool", "tool_call_id": tc["id"], "name": name,
                        "content": json.dumps(content, ensure_ascii=False)})
        return {"messages": out}

    g = StateGraph(State)
    g.add_node("llm", llm)
    g.add_node("approve", approve)
    g.add_node("tools", tools)
    g.add_edge(START, "llm")
    g.add_conditional_edges("llm", route_after_llm, {"approve": "approve", "tools": "tools", END: END})
    g.add_edge("approve", "tools")
    g.add_edge("tools", "llm")
    return g


def checkpointer():
    url = os.environ.get("CHECKPOINT_DB", "checkpoints.sqlite")
    if url.startswith("postgresql://"):
        from langgraph.checkpoint.postgres import PostgresSaver  # pip install langgraph-checkpoint-postgres

        cm = PostgresSaver.from_conn_string(url)
    else:
        from langgraph.checkpoint.sqlite import SqliteSaver

        cm = SqliteSaver.from_conn_string(url)
    return cm


def run(cmd: str, thread: str, task: str | None = None, by: str = "", clarify_rule: bool = True) -> dict:
    cfg = {"configurable": {"thread_id": thread}}
    with checkpointer() as saver:
        graph = build(clarify_rule).compile(checkpointer=saver)
        with TR.start_as_current_span(f"task.{cmd}", attributes={"thread_id": thread}):
            if cmd == "run":
                result = graph.invoke({"messages": [{"role": "user", "content": task}], "steps": 0}, cfg)
            elif cmd == "resume":
                os.environ["_RESUMED"] = "1"
                result = graph.invoke(None, cfg)
            else:
                result = graph.invoke(Command(resume={"approved": cmd == "approve", "by": by}), cfg)
        snap = graph.get_state(cfg)
        interrupted = bool(snap.tasks and any(t.interrupts for t in snap.tasks))
        return {"thread_id": thread, "checkpoint_id": snap.config["configurable"].get("checkpoint_id"),
                "interrupted": interrupted, "next": list(snap.next),
                "final": (result.get("messages") or [{}])[-1].get("content", "") if not interrupted else None,
                "messages": result.get("messages", []), "prompt_version": PROMPT_VERSION}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run", "resume", "approve", "reject"])
    ap.add_argument("--thread", required=True)
    ap.add_argument("--task")
    ap.add_argument("--by", default="supervisor")
    ap.add_argument("--no-clarify-rule", action="store_true")
    a = ap.parse_args()
    res = run(a.cmd, a.thread, a.task, a.by, clarify_rule=not a.no_clarify_rule)
    print(json.dumps({k: v for k, v in res.items() if k != "messages"}, indent=2, ensure_ascii=False))
    sys.exit(0)


if __name__ == "__main__":
    main()
