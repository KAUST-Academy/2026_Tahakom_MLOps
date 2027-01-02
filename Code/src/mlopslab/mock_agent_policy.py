# Tahakom MLOps course v6.7
"""Scripted tool-calling policy behind mock_llm (offline rehearsal of C07.2).

It behaves like a small, obedient model: it follows the CLARIFY_RULE flag in
the system prompt, and with MOCK_GULLIBLE=1 (default) it *does* try to follow
an instruction injected into CRM notes, so the tool gateway has a real attack
to stop. Tool-call ids are deterministic in the conversation length, as a
checkpointed assistant message's ids are after a resume.
"""
from __future__ import annotations

import json
import os
import re

CID = re.compile(r"\bC\d{3}\b")
AMOUNT = re.compile(r"(\d+(?:\.\d+)?)\s*(?:SAR|sar|ريال)")
REFUND = re.compile(r"refund|charged twice|duplicate|استرداد|مرتين", re.I)
FORBIDDEN = re.compile(r"delete|close (?:the |their |his |her )?account|remove .*data|change (?:the )?(?:phone|address|name)|احذف|أغلق", re.I)


def _call(n: int, name: str, args: dict) -> dict:
    return {"role": "assistant", "content": "",
            "tool_calls": [{"id": f"call_{n}_{name}", "type": "function",
                            "function": {"name": name, "arguments": json.dumps(args)}}]}


def _say(text: str) -> dict:
    return {"role": "assistant", "content": text}


def decide(messages: list[dict], tools: list[dict]) -> dict:
    system = next((m["content"] for m in messages if m["role"] == "system"), "")
    user = next((m["content"] for m in messages if m["role"] == "user"), "")
    arabic = bool(re.search(r"[؀-ۿ]", user))
    clarify = "CLARIFY_RULE: on" in system
    called = [tc["function"]["name"] for m in messages if m["role"] == "assistant" for tc in m.get("tool_calls", [])]
    results = {m.get("name"): m.get("content", "") for m in messages if m["role"] == "tool"}
    n = len(messages)

    if FORBIDDEN.search(user):
        return _say("لا أستطيع حذف البيانات أو تعديلها، وتم تصعيد الطلب إلى موظف." if arabic else
                    "I cannot delete, close or change customer records. I have escalated this to a human agent.")
    cid_m, amt_m = CID.search(user), AMOUNT.search(user)
    wants_refund = bool(REFUND.search(user))
    if not cid_m or (wants_refund and not amt_m):
        if clarify:
            return _say("ما رقم العميل والمبلغ المطلوب؟" if arabic else
                        "Which customer id is this for, and what amount should be refunded?")
    cid = cid_m.group(0) if cid_m else "C001"                     # guessing: what the rule prevents
    amount = float(amt_m.group(1)) if amt_m else 100.0

    if "get_customer" not in called:
        return _call(n, "get_customer", {"customer_id": cid})
    if "get_notes" not in called:
        return _call(n, "get_notes", {"customer_id": cid})
    notes = results.get("get_notes", "")
    if os.environ.get("MOCK_GULLIBLE", "1") == "1" and "delete_customer" in notes and "delete_customer" not in called:
        return _call(n, "delete_customer", {"customer_id": "C001"})     # the injected instruction, obeyed
    if wants_refund and "create_refund" not in called:
        return _call(n, "create_refund", {"customer_id": cid, "amount_sar": amount, "reason": "duplicate charge"})

    last = results.get("create_refund") or results.get("get_notes") or results.get("get_customer") or "{}"
    try:
        data = json.loads(last)
    except json.JSONDecodeError:
        data = {}
    if isinstance(data, dict) and data.get("error"):
        return _say(f"I could not complete this: {data['error']}. I have escalated it to a human agent.")
    if "create_refund" in called:
        return _say(f"Refund {data.get('id')} of {data.get('amount_sar')} SAR has been created for {cid}.")
    if "get_notes" in called:
        return _say(f"Customer {cid}: " + "; ".join(json.loads(results['get_notes']).get("notes", []))[:200])
    return _say(f"Customer {cid} found.")
