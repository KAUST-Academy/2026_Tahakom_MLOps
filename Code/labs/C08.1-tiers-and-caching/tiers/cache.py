# Tahakom MLOps course v6.7
"""Version-aware prediction cache (Redis in the cluster, in-memory LRU locally).

key = H(model name, model version, tokenizer version, normalized text)

Because the version is part of the key, a new model version can never be
served a stale answer from the old one: invalidation is structural, not a
cron job. Normalization is the same function the model uses, so "Hi, I LOST my
card" and "hi, i lost my card" share an entry, and Arabic diacritics do too.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from collections import OrderedDict

from mlopslab.text import normalize

TOKENIZER_VERSION = "hash-v1"


def cache_key(model: str, version: str, text: str) -> str:
    h = hashlib.sha256(f"{model}\x1f{version}\x1f{TOKENIZER_VERSION}\x1f{normalize(text)}".encode()).hexdigest()
    return f"pred:{model}:{version}:{h[:32]}"


class MemoryCache:
    def __init__(self, max_items: int = 50_000, ttl_s: int = 3600):
        self.d: OrderedDict[str, tuple[float, str]] = OrderedDict()
        self.max, self.ttl = max_items, ttl_s

    def get_many(self, keys: list[str]) -> list[dict | None]:
        out, now = [], time.time()
        for k in keys:
            v = self.d.get(k)
            if v and now - v[0] < self.ttl:
                self.d.move_to_end(k)
                out.append(json.loads(v[1]))
            else:
                out.append(None)
        return out

    def set_many(self, items: dict[str, dict]) -> None:
        for k, v in items.items():
            self.d[k] = (time.time(), json.dumps(v))
            self.d.move_to_end(k)
        while len(self.d) > self.max:
            self.d.popitem(last=False)


class RedisCache:
    def __init__(self, url: str, ttl_s: int = 3600):
        import redis

        self.r, self.ttl = redis.Redis.from_url(url, socket_timeout=0.05), ttl_s

    def get_many(self, keys):
        try:
            return [json.loads(v) if v else None for v in self.r.mget(keys)]
        except Exception:      # a cache outage must degrade to misses, never to errors
            return [None] * len(keys)

    def set_many(self, items):
        try:
            p = self.r.pipeline()
            for k, v in items.items():
                p.set(k, json.dumps(v), ex=self.ttl)
            p.execute()
        except Exception:
            pass


def make_cache():
    url = os.environ.get("REDIS_URL")
    return RedisCache(url) if url else MemoryCache()
