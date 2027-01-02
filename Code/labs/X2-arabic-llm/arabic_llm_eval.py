#!/usr/bin/env python3
# Tahakom MLOps course v6.7
"""Arabic quality of the agent-assist path, per model or adapter.

    python arabic_llm_eval.py --assist http://localhost:8200 --adapters Qwen/Qwen3-0.6B tone-arabic
    # ALLaM on the GPU route: deploy manifests/vllm-allam-l4.yaml, point the assist service's
    # LLM_URL at it, and pass --adapters ALLaM-7B

For each of the 39 Arabic questions, and the same questions with diacritics:
  - arabic_share   fraction of letters in the draft that are Arabic (a reply in English fails)
  - fact_correct   the policy's decisive number or phrase appears (mlopslab.policy.FACT_CHECKS;
                   Western or Arabic-Indic digits)
  - fallback       the guardrail replaced the draft with the safe template
The 78 drafts are 13 policies x 3 phrasings x 2 variants, so intervals are
computed over policies (cluster bootstrap), not over drafts.
Run it three times per model: small models vary from run to run.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from arabic_robustness import diacritize  # noqa: E402

from mlopslab.evidence import record  # noqa: E402
from mlopslab.metrics import grouped_rate  # noqa: E402
from mlopslab.policy import fact_present  # noqa: E402

AR = re.compile(r"[؀-ۿ]")
LATIN = re.compile(r"[A-Za-z]")
FALLBACK = "سيقوم أحد الموظفين بمراجعة طلبك."


def arabic_share(s: str) -> float:
    a, latin = len(AR.findall(s)), len(LATIN.findall(s))
    return a / max(a + latin, 1)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--assist", default="http://localhost:8200")
    ap.add_argument("--adapters", nargs="+", default=["Qwen/Qwen3-0.6B"])
    ap.add_argument("--out", default="results/arabic_llm_eval.json")
    ap.add_argument("--llm-url", default=os.environ.get("LLM_URL", "http://localhost:8000/v1"),
                    help="the LLM behind the assist service; used to detect the mock")
    ap.add_argument("--label", default=None, help="default: 'demonstrated' when --llm-url serves the mock, else 'measured'")
    a = ap.parse_args()
    try:
        served = httpx.get(f"{a.llm_url}/models", timeout=3).json()["data"][0]["id"]
    except Exception:
        served = None
    label = a.label or ("demonstrated" if served == "mock" else "measured")
    if served == "mock":
        print("LLM is the mock: results are mechanics only (fact correctness = Arabic top-1 retrieval precision); "
              f"label '{label}'. The mock ignores the adapter name, so the adapters will score the same.")
    qa = [json.loads(x) for x in (ROOT / "capstone/eval/rag_qa.jsonl").read_text().splitlines()]
    ar = [q for q in qa if q["lang"] == "ar"]
    results = {}
    with httpx.Client(timeout=120) as c:
        for adapter in a.adapters:
            rows = []
            for q in ar:
                for variant, text in (("original", q["question"]), ("diacritics", diacritize(q["question"]))):
                    r = c.post(f"{a.assist}/v1/draft", json={"message": text, "adapter": adapter}).raise_for_status().json()
                    draft = r.get("draft", "")
                    rows.append({"id": q["id"], "policy": q["fact"], "variant": variant,
                                 "arabic_share": round(arabic_share(draft), 3),
                                 "fact_correct": fact_present(q["fact"], "ar", draft),
                                 "fallback": draft.strip() == FALLBACK})
            n = len(rows)
            results[adapter] = {
                "n": n,
                "arabic_reply_rate": round(sum(r["arabic_share"] >= 0.8 for r in rows) / n, 3),
                "fact_correct": round(sum(r["fact_correct"] for r in rows) / n, 3),
                "fallback_rate": round(sum(r["fallback"] for r in rows) / n, 3),
                "fact_correct_diacritics": round(sum(r["fact_correct"] for r in rows if r["variant"] == "diacritics")
                                                 / (n / 2), 3)}
            # 78 rows = 13 policies x 3 phrasings x 2 variants: the policy is the independent unit
            for key, ok in (("fact_correct", lambda r: r["fact_correct"]),
                            ("arabic_reply_rate", lambda r: r["arabic_share"] >= 0.8)):
                groups: dict[str, list[bool]] = {}
                for r in rows:
                    groups.setdefault(r["policy"], []).append(ok(r))
                g = grouped_rate(groups)
                results[adapter][f"{key}_ci95_by_policy"] = g["ci95_group_bootstrap"]
                results[adapter][f"{key}_effective_n"] = g["effective_n"]
            print(adapter, results[adapter])
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(results, indent=2))
    record("X2", "arabic_llm_eval", {"assist": a.assist, "results": results, "label": label, "evidence_label": label,
                                    "llm_served_model": served})


if __name__ == "__main__":
    main()
