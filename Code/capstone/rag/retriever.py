# Tahakom MLOps course v6.5
"""Retrieval over the policy corpus.

Offline / CPU route: BM25 over the course normalizer's tokens (works for Arabic
and English, no download). GPU route: dense embeddings with BAAI/bge-m3
(multilingual) via sentence-transformers, same interface. Every index carries
the corpus snapshot digest, which the assist service returns with each draft.

BM25 analyzers (``BM25_ANALYZER``): ``light`` (default since v2) adds Arabic
light stemming after normalization: one article or conjunction prefix
(al-, wal-, bil-, kal-, fal-, lil-, wa-) and one common suffix are removed,
the light10 rule set of Larkey et al. English tokens are unchanged. ``plain``
is the v1 analyzer, kept for comparison: Arabic hit@3 0.74 plain, 0.87 light on
the 39 Arabic evaluation items, English 1.00 either way.
"""
from __future__ import annotations

import json
import math
import os
from collections import Counter
from pathlib import Path

from mlopslab.text import light_stem, normalize, tokens

HERE = Path(__file__).resolve().parent


def _words(text: str, analyzer: str = "light") -> list[str]:
    words = [t for t in tokens(text) if "_" not in t]       # unigrams only for BM25
    return [light_stem(w) for w in words] if analyzer == "light" else words


class BM25Index:
    def __init__(self, corpus_dir: Path = HERE / "corpus", k1: float = 1.4, b: float = 0.75,
                 analyzer: str | None = None):
        self.analyzer = analyzer or os.environ.get("BM25_ANALYZER", "light")
        self.kind = f"bm25-{self.analyzer}"
        meta = json.loads((HERE / "CORPUS.json").read_text())
        self.snapshot = meta["snapshot"]
        self.names = sorted(meta["docs"])
        self.texts = [(corpus_dir / n).read_text() for n in self.names]
        self.docs = [_words(t, self.analyzer) for t in self.texts]
        self.df = Counter(w for d in self.docs for w in set(d))
        self.avg = sum(map(len, self.docs)) / len(self.docs)
        self.k1, self.b, self.n = k1, b, len(self.docs)
        self.tf = [Counter(d) for d in self.docs]

    def search(self, query: str, k: int = 3) -> list[dict]:
        q = _words(query, self.analyzer)
        scores = []
        for i, tf in enumerate(self.tf):
            s = 0.0
            for w in q:
                if w not in tf:
                    continue
                idf = math.log(1 + (self.n - self.df[w] + 0.5) / (self.df[w] + 0.5))
                s += idf * tf[w] * (self.k1 + 1) / (tf[w] + self.k1 * (1 - self.b + self.b * len(self.docs[i]) / self.avg))
            scores.append(s)
        top = sorted(range(self.n), key=lambda i: -scores[i])[:k]
        return [{"doc": self.names[i], "score": round(scores[i], 3), "text": self.texts[i]} for i in top]


class DenseIndex:
    kind = "bge-m3"

    def __init__(self, model_path: str = os.environ.get("EMBED_MODEL", "/assets/bge-m3")):
        import numpy as np
        from sentence_transformers import SentenceTransformer

        meta = json.loads((HERE / "CORPUS.json").read_text())
        self.snapshot = meta["snapshot"]
        self.names = sorted(meta["docs"])
        self.texts = [(HERE / "corpus" / n).read_text() for n in self.names]
        self.model = SentenceTransformer(model_path)
        self.emb = self.model.encode([normalize(t) for t in self.texts], normalize_embeddings=True)
        self.np = np

    def search(self, query: str, k: int = 3) -> list[dict]:
        q = self.model.encode([normalize(query)], normalize_embeddings=True)[0]
        s = self.emb @ q
        top = self.np.argsort(-s)[:k]
        return [{"doc": self.names[i], "score": round(float(s[i]), 3), "text": self.texts[i]} for i in top]


def make_index():
    return DenseIndex() if os.environ.get("RETRIEVER", "bm25") == "bge-m3" else BM25Index()
