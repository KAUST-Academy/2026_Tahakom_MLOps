# Tahakom MLOps course v6.4
"""Hashing tokenizer shared by training, export, serving and monitoring.

It needs no vocabulary download, so the CPU and air-gapped routes work. It
handles Arabic with a light normalization (diacritics, alef/yaa/taa marbuta
forms, tatweel) so the two languages share one model.

The output contract matches a Hugging Face encoder export:
    input_ids:      int64 [batch, MAX_LEN]
    attention_mask: int64 [batch, MAX_LEN]
so a Triton/KServe config written for the tiny model also fits DistilBERT.
"""
from __future__ import annotations

import hashlib
import re
import unicodedata

import numpy as np

from . import MAX_LEN, VOCAB_BUCKETS

PAD_ID = 0
_AR_DIACRITICS = re.compile(r"[ؐ-ًؚ-ٰٟۖ-ۭ]")
_TOKEN = re.compile(r"[\w']+", re.UNICODE)


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower()
    text = _AR_DIACRITICS.sub("", text)
    text = text.replace("ـ", "")  # tatweel
    text = re.sub("[إأآا]", "ا", text)
    text = text.replace("ى", "ي").replace("ة", "ه")
    return text


_ARABIC = re.compile(r"[\u0600-\u06FF]")
AR_PREFIXES = ("وال", "بال", "كال", "فال", "لل", "ال", "و")   # longest first (light10)
AR_SUFFIXES = ("ها", "ان", "ات", "ون", "ين", "يه", "ه", "ي")    # after normalize: taa marbuta is already haa


def light_stem(word: str) -> str:
    """Strip at most one prefix and one suffix from an Arabic word, keeping at least two letters."""
    if not _ARABIC.search(word):
        return word
    for p in AR_PREFIXES:
        if word.startswith(p) and len(word) - len(p) >= 2:
            word = word[len(p):]
            break
    for s in AR_SUFFIXES:
        if word.endswith(s) and len(word) - len(s) >= 2:
            word = word[: -len(s)]
            break
    return word


def _bucket(token: str) -> int:
    d = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
    return 1 + int.from_bytes(d, "little") % (VOCAB_BUCKETS - 1)


def tokens(text: str) -> list[str]:
    words = _TOKEN.findall(normalize(text))
    bigrams = [f"{a}_{b}" for a, b in zip(words, words[1:])]
    return words + bigrams


def encode(text: str, max_len: int = MAX_LEN) -> tuple[list[int], list[int]]:
    ids = [_bucket(t) for t in tokens(text)][:max_len]
    mask = [1] * len(ids)
    pad = max_len - len(ids)
    return ids + [PAD_ID] * pad, mask + [0] * pad


def encode_batch(texts: list[str], max_len: int = MAX_LEN) -> dict[str, np.ndarray]:
    ids, masks = zip(*(encode(t, max_len) for t in texts)) if texts else ((), ())
    return {
        "input_ids": np.asarray(ids, dtype=np.int64).reshape(len(texts), max_len),
        "attention_mask": np.asarray(masks, dtype=np.int64).reshape(len(texts), max_len),
    }
