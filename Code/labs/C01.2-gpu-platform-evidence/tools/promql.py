# Tahakom MLOps course v6.7
"""Tiny Prometheus HTTP API client shared by the C01.2 tools (no extra deps)."""
from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request

PROM_URL = os.environ.get("PROM_URL", "http://localhost:9090")


def query(expr: str, time: float | None = None) -> list[dict]:
    params = {"query": expr}
    if time:
        params["time"] = str(time)
    url = f"{PROM_URL}/api/v1/query?{urllib.parse.urlencode(params)}"
    with urllib.request.urlopen(url, timeout=30) as r:
        body = json.load(r)
    if body.get("status") != "success":
        raise RuntimeError(body)
    return body["data"]["result"]
