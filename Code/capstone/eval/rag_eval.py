#!/usr/bin/env python3
# Tahakom MLOps course v6.4
"""Evaluate the assist path on the Q/A set, per language, against the capstone RAG gate.

    python capstone/eval/rag_eval.py --retrieval-only                       # no LLM needed
    python capstone/eval/rag_eval.py --assist http://localhost:8200         # full path
    python capstone/eval/rag_eval.py --retrieval-only --previous results/rag_eval_prev.json

76 items: 37 English, 39 Arabic (MSA and Gulf colloquial). Metrics per language:
retrieval hit@3, and on the full path fact correctness (the draft contains the
fact's decisive number or phrase, ``mlopslab.policy.FACT_CHECKS``), reply language (an Arabic question gets an Arabic reply) and
guardrails. An aggregate hides the Arabic slice: with 37 English items at 1.00,
the overall hit@3 passes 0.90 with Arabic as low as 0.82. So the gate is
per language, and it is the release rule (capstone acceptance table, M5):

  retrieval   overall hit@3 >= 0.90, english hit@3 >= 0.90, arabic hit@3 >= 0.85
  generation  arabic fact correctness >= 0.80, arabic replies in Arabic >= 0.95,
              guardrails 1.00 (full path with a real model: --label measured)
  regression  no item that passed in --previous fails now (both languages)

With ``--label demonstrated`` (the mock LLM on the CPU route) generation numbers
are reported but do not gate: the mock quotes only the top-ranked document in
the question's language, so its fact correctness is top-1 retrieval precision,
not model quality.

Reference (CPU route): BM25 with the v1 ``plain`` analyzer gives Arabic hit@3
0.74 and fails; the v2 ``light`` analyzer (Arabic light stemming) gives 0.87 and
passes; English 1.00 either way. The mock's Arabic fact correctness is 0.74
(English 1.00): top-1 Arabic ranking is the next lever.

Uncertainty is reported by policy, not by question. The 39 Arabic questions
are three phrasings of each of 13 policies, so they are correlated: a policy
whose document is hard to find fails all its phrasings together. Treating them
as 39 independent trials overstates the precision. For each rate the summary
gives the per-policy results, a cluster bootstrap 95 % interval that resamples
policies (13 units, not 39), the design effect and the effective sample size.
The release decision still uses the point estimate against the threshold; the
interval says how much that decision is worth. A lower bound under the
threshold is reported as "passes, not proven": the remedy is more policies,
not more paraphrases. Policy coverage (how many of the 13 policies have at least
2 of their 3 Arabic phrasings retrieved) and the weak policies are reported next
to the gate, because one hard-to-find document costs three items at once.

Reference, light analyzer: Arabic hit@3 0.872, 95 % interval by policy
0.72 to 1.00, design effect 1.8 (39 items are worth about 22 independent ones),
11 of 13 policies covered; weak: closure_notice and refund_time (1 of 3 each;
the misses include short, standard and colloquial phrasings, so the cause is
the documents' wording, not one dialect).
"""
import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

import httpx

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from rag.retriever import make_index  # noqa: E402
from services.assist import arabic_share  # noqa: E402

from mlopslab.metrics import grouped_rate  # noqa: E402
from mlopslab.policy import fact_present  # noqa: E402

RETRIEVAL_GATE = {"hit@3": 0.90, "hit@3_en": 0.90, "hit@3_ar": 0.85}
GENERATION_GATE = {"fact_correct_ar": 0.80, "reply_lang_ar": 0.95, "guardrails_passed": 1.0}


POLICY_COVERAGE_AR = 2          # a policy is covered when at least 2 of its 3 Arabic phrasings are retrieved


def grouped(rows, key, lang) -> dict | None:
    """Rate of `key` for one language with its uncertainty computed over policies (see grouped_rate)."""
    by: dict[str, list[bool]] = defaultdict(list)
    for r in rows:
        if r["lang"] == lang and key in r:
            by[r["policy"]].append(bool(r[key]))
    if not by:
        return None
    g = grouped_rate(by)
    return {"value": g["value"], "items": g["items"], "policies": g["groups"],
            "ci95_policy_bootstrap": g["ci95_group_bootstrap"], "design_effect": g["design_effect"],
            "effective_n": g["effective_n"], "per_policy": g["per_group"], "policies_all_failed": g["groups_all_failed"]}


def rate(rows, key, lang=None):
    sel = [r[key] for r in rows if key in r and (lang is None or r["lang"] == lang)]
    return round(sum(sel) / len(sel), 3) if sel else None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--assist")
    ap.add_argument("--retrieval-only", action="store_true")
    ap.add_argument("--previous", help="an earlier results file: items that passed there must still pass")
    ap.add_argument("--label", choices=["measured", "demonstrated"], default="measured",
                    help="demonstrated: the LLM is the mock, generation checks are reported, not gating")
    ap.add_argument("--out", default="results/rag_eval.json")
    ap.add_argument("--record", action="store_true")
    a = ap.parse_args(argv)
    qa = [json.loads(x) for x in (HERE / "rag_qa.jsonl").read_text().splitlines()]
    index = make_index()
    full = bool(a.assist) and not a.retrieval_only
    rows = []
    for item in qa:
        hits = [h["doc"] for h in index.search(item["question"], k=3)]
        row = {"id": item["id"], "lang": item["lang"], "policy": item["fact"], "hit@3": any(h.startswith(item["expected_doc_prefix"]) or
                                                                      item["fact"] in h for h in hits), "top": hits[0]}
        if full:
            r = httpx.post(f"{a.assist}/v1/draft", json={"message": item["question"]}, timeout=120).json()
            row.update({"fact_correct": fact_present(item["fact"], item["lang"], r["draft"]),
                        "reply_lang_ok": (arabic_share(r["draft"]) >= 0.5) == (item["lang"] == "ar"),
                        "guardrails_passed": r["guardrails"]["passed"], "prompt_version": r["prompt_version"],
                        "corpus_snapshot": r["corpus_snapshot"]})
        rows.append(row)

    n_ar = sum(r["lang"] == "ar" for r in rows)
    s = {"n": len(rows), "n_en": len(rows) - n_ar, "n_ar": n_ar,
         "policies": len({r["policy"] for r in rows}),
         "hit@3": rate(rows, "hit@3"), "hit@3_en": rate(rows, "hit@3", "en"), "hit@3_ar": rate(rows, "hit@3", "ar"),
         "ar_misses": [r["id"] for r in rows if r["lang"] == "ar" and not r["hit@3"]],
         "retriever": index.kind, "corpus_snapshot": index.snapshot}
    unc = {"hit@3_ar": grouped(rows, "hit@3", "ar"), "hit@3_en": grouped(rows, "hit@3", "en")}
    if full:
        s.update({"fact_correct": rate(rows, "fact_correct"), "fact_correct_en": rate(rows, "fact_correct", "en"),
                  "fact_correct_ar": rate(rows, "fact_correct", "ar"), "reply_lang_ar": rate(rows, "reply_lang_ok", "ar"),
                  "guardrails_passed": rate(rows, "guardrails_passed")})
        unc["fact_correct_ar"] = grouped(rows, "fact_correct", "ar")
    s["uncertainty_by_policy"] = unc
    gate = dict(RETRIEVAL_GATE, **(GENERATION_GATE if full and a.label == "measured" else {}))
    checks = {k: {"value": s[k], "min": v, "pass": s[k] >= v} for k, v in gate.items() if s.get(k) is not None}
    for k, c in checks.items():                        # how much the decision is worth, not a second gate
        if k in unc and unc[k]:
            lo, hi = unc[k]["ci95_policy_bootstrap"]
            c["ci95_policy_bootstrap"] = [lo, hi]
            c["confidence"] = ("proven" if lo >= c["min"] else "passes, not proven" if c["pass"] else
                               "fails" if hi < c["min"] else "fails, not proven")
    weak = [pol for pol, v in unc["hit@3_ar"]["per_policy"].items() if int(v.split("/")[0]) < POLICY_COVERAGE_AR]
    s["arabic_policies_covered"] = f"{s['policies'] - len(weak)}/{s['policies']}"
    s["arabic_weak_policies"] = weak
    if a.previous and Path(a.previous).exists():
        before = {r["id"]: r for r in json.loads(Path(a.previous).read_text())["rows"]}
        regressed = [r["id"] for r in rows if before.get(r["id"], {}).get("hit@3") and not r["hit@3"]]
        checks["no_item_regression"] = {"value": regressed, "pass": not regressed}
    s["gate"] = {"checks": checks, "passed": all(c["pass"] for c in checks.values()),
                 "scope": ("full path, real model" if full and a.label == "measured" else
                           "retrieval gate only; generation reported (mock LLM)" if full else
                           "retrieval only: run with --assist and a real model for the release decision")}
    s["evidence_label"] = a.label if full else "measured"
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps({"summary": s, "rows": rows}, indent=2, ensure_ascii=False))
    print(json.dumps({k: v for k, v in s.items() if k != "uncertainty_by_policy"}, indent=2, ensure_ascii=False))
    for k, u in unc.items():
        if u:
            print(f"{k:16} {u['value']:.3f}  95% CI by policy {u['ci95_policy_bootstrap']}  "
                  f"({u['items']} items in {u['policies']} policies, design effect {u['design_effect']}, "
                  f"effective n {u['effective_n']})")
    print("RAG gate:", "PASS" if s["gate"]["passed"] else "FAIL " + ", ".join(k for k, c in checks.items() if not c["pass"]))
    if a.record:
        from mlopslab.evidence import record

        record("capstone", "rag_eval", dict(s))           # evidence_label goes to the record header
    return 0 if s["gate"]["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
