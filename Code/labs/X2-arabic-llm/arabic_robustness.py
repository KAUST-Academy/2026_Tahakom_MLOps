#!/usr/bin/env python3
# Tahakom MLOps course v6.4
"""Arabic retrieval robustness: the same questions, written the ways customers write them.

    python arabic_robustness.py               # BM25 over the course normalizer (every route)
    python arabic_robustness.py --raw         # the same index without Arabic normalization

Customers type with or without diacritics, stretch words with tatweel, and
use alef, yaa and taa marbuta forms interchangeably. A retriever (and a
classifier, and a cache key) that treats these as different words fails on
Arabic while the English numbers look fine. The script perturbs the 39
Arabic questions of the capstone Q/A set and reports retrieval hit@3 per
variant, with and without the normalizer.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "capstone"))

FATHA, KASRA, TATWEEL = "َ", "ِ", "ـ"
AR_LETTER = re.compile(r"[ء-ي]")


def diacritize(q: str) -> str:
    out, n = [], 0
    for ch in q:
        out.append(ch)
        if AR_LETTER.match(ch):
            n += 1
            if n % 2 == 0:
                out.append(FATHA if n % 4 else KASRA)
    return "".join(out)


def tatweel(q: str) -> str:
    return " ".join(w[:2] + TATWEEL + w[2:] if len(w) > 3 and AR_LETTER.match(w[1]) else w for w in q.split())


def orthography(q: str) -> str:
    def word(w: str) -> str:
        if w.startswith("ا"):
            w = "أ" + w[1:]
        if w.endswith("ي"):
            w = w[:-1] + "ى"
        if w.endswith("ه"):
            w = w[:-1] + "ة"
        return w
    return " ".join(word(w) for w in q.split())


VARIANTS = {"original": lambda q: q, "diacritics": diacritize, "tatweel": tatweel, "orthography": orthography}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", action="store_true", help="disable the Arabic normalizer (lowercase + NFKC only)")
    ap.add_argument("--out", default="results/arabic_robustness.json")
    a = ap.parse_args()
    import mlopslab.text as text

    if a.raw:
        text.normalize = lambda s: unicodedata.normalize("NFKC", s).lower()
    from rag.retriever import BM25Index

    index = BM25Index()
    qa = [json.loads(x) for x in (ROOT / "capstone/eval/rag_qa.jsonl").read_text().splitlines()]
    ar = [q for q in qa if q["lang"] == "ar"]
    from mlopslab.metrics import grouped_rate

    result, by_policy = {}, {}
    for name, fn in VARIANTS.items():
        groups: dict[str, list[bool]] = {}
        for q in ar:
            hit = any(h["doc"].startswith(q["expected_doc_prefix"]) for h in index.search(fn(q["question"]), 3))
            groups.setdefault(q["fact"], []).append(hit)
        g = grouped_rate(groups)                       # 39 questions = 13 policies x 3 phrasings
        result[name] = g["value"]
        by_policy[name] = {"ci95_policy_bootstrap": g["ci95_group_bootstrap"], "design_effect": g["design_effect"],
                           "effective_n": g["effective_n"], "policies_all_failed": g["groups_all_failed"]}
    analyzer = index.analyzer
    mode = "raw" if a.raw else "normalized"
    key = mode if analyzer == "light" else f"{mode}_{analyzer}"      # never overwrite the default config's result
    print(f"Arabic hit@3 ({mode}, {len(ar)} questions in {len({q['fact'] for q in ar})} policies): "
          + "  ".join(f"{k}={v} {by_policy[k]['ci95_policy_bootstrap']}" for k, v in result.items()))
    print("example:", ar[0]["question"], "->", diacritize(ar[0]["question"]))
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    out = Path(a.out)
    prev = json.loads(out.read_text()) if out.exists() else {}
    prev[key] = result
    prev[f"{key}_uncertainty_by_policy"] = by_policy
    out.write_text(json.dumps(prev, indent=2, ensure_ascii=False))
    from mlopslab.evidence import record

    record("X2", "arabic_robustness", {"questions": len(ar), "policies": len({q["fact"] for q in ar}),
                                       "uncertainty_unit": "policy (cluster bootstrap)", "default_analyzer": "light",
                                       "last_run": {"analyzer": analyzer, "raw": a.raw, "key": key}, "results": prev},
           route="cpu")


if __name__ == "__main__":
    main()
