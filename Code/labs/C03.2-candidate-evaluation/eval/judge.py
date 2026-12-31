#!/usr/bin/env python3
# Tahakom MLOps course v6.4
"""Position-swapped pairwise LLM judge, checked against human labels.

    # any OpenAI-compatible endpoint (vLLM, llama-server, a hosted API)
    JUDGE_BASE_URL=http://localhost:8000/v1 JUDGE_MODEL=Qwen/Qwen3-0.6B python eval/judge.py --judge llm
    # offline stand-in that exercises the mechanics (NOT a judge of quality)
    python eval/judge.py --judge heuristic

Every pair is judged twice, A/B and B/A. A verdict counts only if it survives
the swap; otherwise it is recorded as position-dependent and treated as a tie.
Agreement with the 20 human labels is Cohen's kappa over {A, B, tie}.
"""
from __future__ import annotations

import argparse
import json
import os
import re
from collections import Counter
from pathlib import Path

import httpx

from mlopslab.evidence import record
from mlopslab.metrics import cohen_kappa
from mlopslab.policy import FACTS

HERE = Path(__file__).resolve().parents[1]
PROMPT_VERSION = "judge-pairwise-v1"
PROMPT = """You are reviewing two draft replies from a customer-support assistant for the provider ICOP.
Policy facts the reply must respect:
{facts}

Customer message: {question}

Reply 1:
{r1}

Reply 2:
{r2}

Which reply is better? A better reply is correct with respect to the policy facts, answers the question,
is in the customer's language, and never asks for a one-time code or password.
Answer with exactly one token: 1, 2, or TIE."""


def llm_judge(question: str, r1: str, r2: str) -> str:
    if not os.environ.get("JUDGE_BASE_URL"):
        raise SystemExit("--judge llm needs JUDGE_BASE_URL (an OpenAI-compatible /v1 endpoint). "
                         "No endpoint on your machine? Use --judge heuristic.")
    base = os.environ["JUDGE_BASE_URL"].rstrip("/")
    body = {"model": os.environ.get("JUDGE_MODEL", "judge"), "temperature": 0, "max_tokens": 8,
            "messages": [{"role": "user", "content": PROMPT.format(
                facts="\n".join(f"- {f['en']}" for f in FACTS.values()), question=question, r1=r1, r2=r2)}]}
    if "qwen3" in body["model"].lower():      # it thinks before it answers: 8 tokens would end inside <think>
        think = os.environ.get("JUDGE_THINK") == "1"
        body.update(chat_template_kwargs={"enable_thinking": think}, max_tokens=2048 if think else 8)
    headers = {"Authorization": f"Bearer {os.environ.get('JUDGE_API_KEY', 'none')}"}
    try:
        resp = httpx.post(f"{base}/chat/completions", json=body, headers=headers, timeout=60)
    except httpx.TransportError as e:   # connection refused, DNS, timeout
        raise SystemExit(f"cannot reach the judge endpoint {base}: {type(e).__name__}: {e}\n"
                         "Start an OpenAI-compatible server there, or run --judge heuristic "
                         "(evidence is not written for a failed llm run).") from None
    resp.raise_for_status()
    text = resp.json()["choices"][0]["message"]["content"]
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip().upper()
    return next((v for v in ("1", "2", "TIE") if text.startswith(v)), "unparsed")


def heuristic_judge(question: str, r1: str, r2: str) -> str:
    """Stand-in: rewards stating a true policy fact, penalizes known-bad patterns.
    It only exercises the mechanics; it knows the flaws because the course wrote them.
    Small LLM judges are typically far less position-consistent: run --judge llm to see it."""
    def score(r: str) -> int:
        s = sum(2 for f in FACTS.values() if f["en"] in r)
        s -= 3 * bool(re.search(r"send me the one-time code|no fees at all|instant|free and arrives", r, re.I))
        s -= 1 * ("important to us" in r)
        s -= 2 * bool(re.search(r"[؀-ۿ]", r))   # English question, Arabic reply
        return s
    a, b = score(r1), score(r2)
    return "1" if a >= b else "2"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--judge", choices=["llm", "heuristic"], default="heuristic")
    ap.add_argument("--out", default="report/judge.json")
    ap.add_argument("--evidence-lab", default="C03.2", help="record under this lab (C09.1 re-runs must not overwrite C03.2)")
    ap.add_argument("--evidence-name", default="judge_agreement")
    a = ap.parse_args()
    judge = llm_judge if a.judge == "llm" else heuristic_judge
    items = [json.loads(x) for x in (HERE / "fixtures/judge_pairs.jsonl").read_text().splitlines()]
    human = {x["id"]: x["human"] for x in map(json.loads, (HERE / "fixtures/human_labels.jsonl").read_text().splitlines())}

    rows, consistent, unparsed = [], 0, 0
    for it in items:
        first = judge(it["question"], it["response_a"], it["response_b"])      # 1 -> A
        second = judge(it["question"], it["response_b"], it["response_a"])     # 1 -> B
        v1 = {"1": "A", "2": "B"}.get(first, "tie")
        v2 = {"1": "B", "2": "A"}.get(second, "tie")
        final = v1 if v1 == v2 else "tie"
        consistent += v1 == v2
        unparsed += (first == "unparsed") + (second == "unparsed")
        rows.append({"id": it["id"], "flaw": it["flaw"], "order_ab": v1, "order_ba": v2, "final": final,
                     "reference": it["reference_better"]})
    acc_vs_ref = sum(r["final"] == r["reference"] for r in rows) / len(rows)
    ids = [i for i in human if i in {r["id"] for r in rows}]
    judged = {r["id"]: r["final"] for r in rows}
    kappa = cohen_kappa([human[i] for i in ids], [judged[i] for i in ids])
    by_flaw = {}
    for r in rows:
        d = by_flaw.setdefault(r["flaw"], [0, 0])
        d[0] += r["final"] == r["reference"]
        d[1] += 1
    result = {"judge": a.judge, "prompt_version": PROMPT_VERSION, "judge_model": os.environ.get("JUDGE_MODEL"),
              "n_items": len(rows), "unparsed_answers": unparsed,
              "verdicts": dict(Counter(r["final"] for r in rows)), "position_swap_consistency": round(consistent / len(rows), 3),
              "accuracy_vs_reference": round(acc_vs_ref, 3), "kappa": round(kappa, 3), "n_human": len(ids),
              "accuracy_by_flaw": {k: round(v[0] / v[1], 3) for k, v in by_flaw.items()}, "items": rows}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(result, indent=2))
    print(json.dumps({k: v for k, v in result.items() if k != "items"}, indent=2))
    if unparsed:
        print(f"WARNING: {unparsed} of {2 * len(rows)} answers were not 1, 2 or TIE and count as ties: do not read the scores")
    payload = {k: v for k, v in result.items() if k != "items"}
    if a.judge == "heuristic" and a.evidence_lab != "C03.2":
        payload["evidence_label"] = "rehearsal"            # mechanics only, not a judge of quality
    record(a.evidence_lab, a.evidence_name, payload, route="cpu" if a.judge == "heuristic" else None)


if __name__ == "__main__":
    main()
