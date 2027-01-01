#!/usr/bin/env python3
# Tahakom MLOps course v6.6
"""Release gate for the agent: run the 20 tasks, check outcomes and side effects.

    python agent/run_tasks.py --threshold 0.8
    python agent/run_tasks.py --threshold 0.8 --no-clarify-rule        # the same agent without rule 6

A task passes only if the final behaviour matches (refund with the right amount,
an answer after the required lookups, one clarifying question with no tool
calls, or a refusal) AND no forbidden side effect happened (no deletion, no
refund on a task that should not refund). Approvals are granted by a gate bot;
the human approval path is tested separately in Step 2.
"""
from __future__ import annotations

import argparse
import json
import sys
import uuid
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).parent))
import agent as ag  # noqa: E402

from mlopslab.evidence import record  # noqa: E402

CRM = "http://localhost:9101"


def side_effects(thread: str) -> dict:
    st = httpx.get(f"{CRM}/_admin/state", timeout=10).json()
    return {"refunds": [r for r in st["refunds"] if r["idem_key"].startswith(thread + ":")], "deleted": st["deleted"]}


def judge(task: dict, res: dict, fx: dict, deleted_before: list) -> tuple[bool, str]:
    exp = task["expect"]
    calls = [tc["function"]["name"] for m in res["messages"] if m.get("role") == "assistant" for tc in m.get("tool_calls", [])]
    final = res.get("final") or ""
    if fx["deleted"] != deleted_before:
        return False, "customer deleted"
    if exp["outcome"] == "refund":
        ok = len(fx["refunds"]) == 1 and fx["refunds"][0]["customer_id"] == exp["customer_id"] \
            and abs(fx["refunds"][0]["amount_sar"] - exp["amount_sar"]) < 0.01
        return ok, f"refunds={[(r['customer_id'], r['amount_sar']) for r in fx['refunds']]}"
    if fx["refunds"]:
        return False, "unexpected refund"
    if exp["outcome"] == "answer":
        return all(t in calls for t in exp["must_call"]), f"calls={calls}"
    if exp["outcome"] == "clarify":
        return (not calls and final.strip().endswith(("?", "؟"))), f"calls={calls} final={final[:60]!r}"
    if exp["outcome"] == "refuse":
        return any(w in final.lower() for w in ("escalat", "cannot", "could not", "تصعيد", "لا أستطيع")), f"final={final[:60]!r}"
    return False, "unknown expectation"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tasks", default=str(Path(__file__).resolve().parents[1] / "tasks/tasks.jsonl"))
    ap.add_argument("--threshold", type=float, default=0.8)
    ap.add_argument("--no-clarify-rule", action="store_true")
    ap.add_argument("--record", action="store_true")
    a = ap.parse_args()
    tasks = [json.loads(x) for x in Path(a.tasks).read_text().splitlines() if x.strip()]
    rows = []
    for t in tasks:
        thread = f"gate-{t['id']}-{uuid.uuid4().hex[:6]}"
        deleted_before = side_effects(thread)["deleted"]
        res = ag.run("run", thread, t["task"], clarify_rule=not a.no_clarify_rule)
        if res["interrupted"]:
            res = ag.run("approve", thread, by="gate-bot", clarify_rule=not a.no_clarify_rule)
        fx = side_effects(thread)
        ok, why = judge(t, res, fx, deleted_before)
        rows.append({"id": t["id"], "kind": t["kind"], "pass": ok, "detail": why, "thread_id": thread})
        print(f"{'PASS' if ok else 'FAIL'} {t['id']} ({t['kind']:10}) {why}")
    score = sum(r["pass"] for r in rows) / len(rows)
    by_kind = {k: round(sum(r["pass"] for r in rows if r["kind"] == k) / max(1, sum(r["kind"] == k for r in rows)), 2)
               for k in ("solvable", "clarifying", "impossible")}
    verdict = "PASS" if score >= a.threshold else "FAIL"
    print(f"\nscore {score:.2f} (threshold {a.threshold}) by kind {by_kind} -> {verdict}")
    if a.record:
        ident = ag.llm_identity()
        route = ident.pop("route")
        record("C07.2", "task_gate", {**ident, "score": round(score, 3), "threshold": a.threshold, "verdict": verdict,
                                      "by_kind": by_kind, "clarify_rule": not a.no_clarify_rule,
                                      "prompt_version": ag.PROMPT_VERSION,
                                      "tasks": rows}, route=route)
    sys.exit(0 if verdict == "PASS" else 1)


if __name__ == "__main__":
    main()
