#!/usr/bin/env python3
# Tahakom MLOps course v6.4
"""Arabic tokenizer fertility: why vocabulary matters for cost, context and KV memory.

    python fertility.py                               # offline: trains two small BPE tokenizers
    python fertility.py --hf /assets/qwen3-0.6b /assets/allam-7b   # GPU/cloud route: real tokenizers

Fertility = tokens per word. A tokenizer whose vocabulary was learned mostly
from English splits Arabic words into many pieces: the same message costs
more tokens, fills the context window sooner and needs more KV-cache memory.
ALLaM's answer was to extend a Llama-2 vocabulary with Arabic tokens; this
script reproduces the effect at small scale with two byte-level BPE
tokenizers of the same size, one trained on English only and one on mixed
English and Arabic text from the course fixtures and policy corpus.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from mlopslab.data import load_split
from mlopslab.evidence import record

ROOT = Path(__file__).resolve().parents[2]
CORPUS = ROOT / "capstone" / "rag" / "corpus"
WORD = re.compile(r"\w+", re.UNICODE)


def texts() -> dict[str, list[str]]:
    fx = ROOT / "data" / "fixtures"
    train, test = load_split("train", fx), load_split("test", fx)
    docs = {p.name: p.read_text() for p in sorted(CORPUS.glob("*.md"))}
    return {
        "train_en": train[train.lang == "en"].text.tolist() + [t for n, t in docs.items() if n.startswith("en-")],
        "train_ar": train[train.lang == "ar"].text.tolist() + [t for n, t in docs.items() if n.startswith("ar-")],
        "eval_en": test[test.lang == "en"].text.tolist(),
        "eval_ar": test[test.lang == "ar"].text.tolist(),
    }


def train_bpe(corpus: list[str], vocab: int):
    from tokenizers import Tokenizer, models, pre_tokenizers, trainers

    tok = Tokenizer(models.BPE(unk_token=None))
    tok.pre_tokenizer = pre_tokenizers.ByteLevel(add_prefix_space=False)
    trainer = trainers.BpeTrainer(vocab_size=vocab, min_frequency=2, show_progress=False,
                                  initial_alphabet=pre_tokenizers.ByteLevel.alphabet())
    tok.train_from_iterator(corpus, trainer)
    return lambda s: len(tok.encode(s).ids)


def hf_counter(path: str):
    from transformers import AutoTokenizer

    tok = AutoTokenizer.from_pretrained(path)
    return lambda s: len(tok(s, add_special_tokens=False)["input_ids"])


def fertility(count, sample: list[str]) -> float:
    words = sum(len(WORD.findall(s)) for s in sample)
    return round(sum(count(s) for s in sample) / max(words, 1), 3)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--vocab", type=int, default=1200)
    ap.add_argument("--hf", nargs="*", default=[], help="local tokenizer directories (GPU/cloud route)")
    ap.add_argument("--out", default="results/fertility.json")
    a = ap.parse_args()
    t = texts()
    rows = []
    if a.hf:
        for path in a.hf:
            c = hf_counter(path)
            rows.append({"tokenizer": Path(path).name, "en": fertility(c, t["eval_en"]), "ar": fertility(c, t["eval_ar"])})
        label = "measured"
    else:
        # same vocabulary size; only the training mix differs (English-only vs English + Arabic)
        en_only = train_bpe(t["train_en"], a.vocab)
        mixed = train_bpe(t["train_en"] + t["train_ar"] * 3, a.vocab)
        rows = [{"tokenizer": f"bpe-{a.vocab}-english-only", "en": fertility(en_only, t["eval_en"]),
                 "ar": fertility(en_only, t["eval_ar"])},
                {"tokenizer": f"bpe-{a.vocab}-english+arabic", "en": fertility(mixed, t["eval_en"]),
                 "ar": fertility(mixed, t["eval_ar"])}]
        label = "demonstrated"
    for r in rows:
        r["ar_over_en"] = round(r["ar"] / r["en"], 2)
    print(f"{'tokenizer':32} {'EN tok/word':>11} {'AR tok/word':>11} {'AR/EN':>6}")
    for r in rows:
        print(f"{r['tokenizer']:32} {r['en']:>11} {r['ar']:>11} {r['ar_over_en']:>6}")
    base = rows[0]["ar"]
    for r in rows[1:]:
        print(f"{r['tokenizer']}: Arabic needs {round(100 * (1 - r['ar'] / base))} % fewer tokens than {rows[0]['tokenizer']}"
              " -> fewer tokens billed, more context, less KV memory per message")
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(rows, indent=2))
    record("X2", "fertility", {"rows": rows, "eval_words": {"en": len(t["eval_en"]), "ar": len(t["eval_ar"])},
                               "evidence_label": label},
           route=None if a.hf else "cpu")
    print(f"evidence label: {label}")


if __name__ == "__main__":
    main()
