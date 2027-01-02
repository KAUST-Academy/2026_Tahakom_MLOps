#!/usr/bin/env python3
# Tahakom MLOps course v6.7
"""An edge node: local inference, store-and-forward uplink, digest-verified model updates.

    # cloud side: publish a model version to the update channel (object-store stand-in)
    python edge/edge_node.py publish --model ../../artifacts/candidates/baseline/model.onnx --version 1
    # the node: 600 requests, uplink cut for requests 150..399, an update offered at request 250
    python edge/edge_node.py run --results http://localhost:9301 --requests 600 --outage 150:400 \
        --update-at 250
    python edge/edge_node.py publish --model ../../artifacts/candidates/baseline/model.onnx --version 2
    python edge/edge_node.py run --results http://localhost:9301 --requests 100 --update-at 50
    python edge/edge_node.py publish --model ../../artifacts/candidates/baseline/model.onnx \
        --version 3 --tamper                                       # digest no longer matches
    python edge/edge_node.py run --results http://localhost:9301 --requests 50 --update-at 1 --record

Hybrid placement in one file: the model runs where the data is (no network on
the latency path, nothing sent when the uplink is down), and the cloud keeps
what needs the cloud (durable results, the model registry). The node owes the
cloud three things: every result eventually, each result at most once in the
result tier (PUT by request_id is idempotent), and never a model it cannot
prove came from the registry.

``--outage a:b`` cuts the uplink in software for requests a..b-1 (labelled as a
simulated partition in the evidence). Stopping the result tier for real gives
the same behaviour: the node only sees connection errors.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sqlite3
import sys
import time
from pathlib import Path

import httpx
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "src"))

from mlopslab.infer import OnnxIntentModel  # noqa: E402

SMOKE = ["my card was charged twice", "أريد إلغاء البطاقة"]
TEXTS = ["where is my transfer", "card blocked abroad", "change my phone number", "loan statement please",
         "لم يصل التحويل", "app keeps crashing on login",
         "dispute a card payment", "كيف أغير رقم الجوال"]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return "sha256:" + h.hexdigest()


# ------------------------------------------------------------------ cloud side
def publish(channel: Path, model: Path, version: int, tamper: bool = False) -> dict:
    """Put a model in the update channel with its digest; --tamper corrupts the file afterwards."""
    channel.mkdir(parents=True, exist_ok=True)
    blob = channel / f"model-v{version}.onnx"
    shutil.copyfile(model, blob)
    manifest = {"version": version, "file": blob.name, "digest": sha256(blob), "published_at": time.time()}
    if tamper:                                         # bytes changed in transit or at rest
        with blob.open("ab") as f:
            f.write(b"\0tampered")
    (channel / "manifest.json").write_text(json.dumps(manifest, indent=1))
    print(f"published v{version} {manifest['digest'][:19]}...{' (file then tampered)' if tamper else ''}")
    return manifest


# ------------------------------------------------------------------ the node
class Outbox:
    """Bounded on-disk spool; oldest results are dropped first when full (and counted)."""

    def __init__(self, path: Path, capacity: int):
        self.db = sqlite3.connect(path)
        self.db.execute("CREATE TABLE IF NOT EXISTS outbox (seq INTEGER PRIMARY KEY AUTOINCREMENT, "
                        "request_id TEXT UNIQUE, body TEXT)")
        self.capacity, self.dropped, self.max_depth = capacity, 0, 0

    def put(self, rid: str, body: dict) -> None:
        self.db.execute("INSERT OR REPLACE INTO outbox(request_id, body) VALUES(?, ?)", (rid, json.dumps(body)))
        n = self.depth()
        if n > self.capacity:
            self.db.execute("DELETE FROM outbox WHERE seq IN (SELECT seq FROM outbox ORDER BY seq LIMIT ?)",
                            (n - self.capacity,))
            self.dropped += n - self.capacity
        self.db.commit()
        self.max_depth = max(self.max_depth, min(n, self.capacity))

    def head(self, n: int) -> list[tuple[int, str, dict]]:
        rows = self.db.execute("SELECT seq, request_id, body FROM outbox ORDER BY seq LIMIT ?", (n,)).fetchall()
        return [(s, r, json.loads(b)) for s, r, b in rows]

    def ack(self, seq: int) -> None:
        self.db.execute("DELETE FROM outbox WHERE seq=?", (seq,))
        self.db.commit()

    def depth(self) -> int:
        return self.db.execute("SELECT count(*) FROM outbox").fetchone()[0]


class EdgeNode:
    def __init__(self, state: Path, channel: Path, client: httpx.Client, spool_max: int = 1000):
        self.state, self.channel, self.client = state, channel, client
        (state / "models").mkdir(parents=True, exist_ok=True)
        self.outbox = Outbox(state / "outbox.db", spool_max)
        self.uplink_up = True
        self.model, self.version = None, 0
        self.updates: list[dict] = []
        current = state / "models" / "current.json"
        if current.exists():                           # restart: load the last verified model
            c = json.loads(current.read_text())
            self._load(state / "models" / c["file"], c["version"])

    def _load(self, path: Path, version: int) -> None:
        self.model, self.version = OnnxIntentModel(path, threads=1), version

    # model updates ------------------------------------------------------
    def check_update(self) -> dict:
        """Pull the channel manifest; install only a newer version whose bytes match its digest."""
        if not self.uplink_up:
            return self._update("deferred", None, "uplink down: keep serving the current version")
        m = json.loads((self.channel / "manifest.json").read_text())
        if m["version"] <= self.version:
            return self._update("current", m["version"], "no newer version")
        staged = self.state / "models" / f"v{m['version']}.onnx.partial"
        shutil.copyfile(self.channel / m["file"], staged)
        got = sha256(staged)
        if got != m["digest"]:
            staged.unlink()
            note = f"digest mismatch: manifest {m['digest'][:19]}..., file {got[:19]}..."
            return self._update("rejected", m["version"], note)
        final = staged.with_name(f"v{m['version']}.onnx")
        staged.rename(final)
        try:
            candidate = OnnxIntentModel(final, threads=1)
            smoke = candidate.predict(SMOKE)
            assert all(p["intent"] for p in smoke)
        except Exception as e:                         # verified but does not load: not installed
            return self._update("rejected", m["version"], f"smoke test failed: {e}")
        self.model, old = candidate, self.version
        self.version = m["version"]
        (self.state / "models" / "current.json").write_text(json.dumps({"version": self.version, "file": final.name}))
        return self._update("installed", m["version"], f"v{old} -> v{self.version}, digest verified, smoke passed")

    def _update(self, status: str, version, note: str) -> dict:
        u = {"status": status, "offered": version, "serving": self.version, "note": note}
        self.updates.append(u)
        print(f"update: {status} ({note})")
        return u

    # requests -------------------------------------------------------------
    def handle(self, rid: str, text: str) -> tuple[dict, float]:
        t0 = time.perf_counter()
        pred = self.model.predict([text])[0]           # local: no network on the latency path
        ms = (time.perf_counter() - t0) * 1000
        body = {"request_id": rid, "model_version": str(self.version), "intents": [pred["intent"]],
                "cache": "miss", "created_at": time.time(), "tier": "edge"}
        self.drain()                                   # make room first when the uplink is back
        self.outbox.put(rid, body)                     # store first, then forward
        self.drain()
        return pred, ms

    def drain(self, max_n: int = 50) -> int:
        sent = 0
        if not self.uplink_up:
            return 0
        for seq, rid, body in self.outbox.head(max_n):
            try:
                r = self.client.put(f"/results/{rid}", json=body, timeout=2.0)
                r.raise_for_status()
            except (httpx.HTTPError, OSError):
                return sent                            # keep it; retry on the next tick
            self.outbox.ack(seq)
            sent += 1
        return sent


def run(a, client: httpx.Client | None = None) -> dict:
    state, channel = Path(a.state), Path(a.channel)
    client = client or httpx.Client(base_url=a.results)
    node = EdgeNode(state, channel, client, a.spool_max)
    if node.model is None:
        node.check_update()                            # first boot: install from the channel
    lo, hi = (int(x) for x in a.outage.split(":")) if a.outage else (-1, -1)
    lat, served, outage_reqs = [], {}, 0
    t_start = time.time()
    for i in range(a.requests):
        node.uplink_up = not (lo <= i < hi)
        outage_reqs += not node.uplink_up
        if i == a.update_at:
            node.check_update()
        rid = f"{a.prefix}-{i:06d}"
        _, ms = node.handle(rid, TEXTS[i % len(TEXTS)])
        lat.append(ms)
        served[str(node.version)] = served.get(str(node.version), 0) + 1
    node.uplink_up = True
    while node.outbox.depth() and node.drain(200):
        pass
    stats = client.get("/stats").json()
    rows_for_run = sum(1 for i in range(a.requests)
                       if client.get(f"/results/{a.prefix}-{i:06d}").status_code == 200)
    result = {
        "requests": a.requests, "local_p50_ms": round(float(np.percentile(lat, 50)), 2),
        "local_p95_ms": round(float(np.percentile(lat, 95)), 2),
        "outage": {"requests": outage_reqs, "kind": "simulated partition" if a.outage else "none",
                   "served_locally_during_outage": outage_reqs},
        "spool": {"capacity": a.spool_max, "max_depth": node.outbox.max_depth, "dropped": node.outbox.dropped,
                  "left_after_drain": node.outbox.depth()},
        "delivered": rows_for_run, "lost_to_overflow": node.outbox.dropped,
        "delivery_complete": rows_for_run == a.requests,
        "delivered_everything_kept": rows_for_run == a.requests - node.outbox.dropped,
        "duplicate_writes_absorbed": stats.get("duplicate_writes_absorbed"),
        "versions_served": served, "updates": node.updates, "seconds": round(time.time() - t_start, 1),
    }
    print(json.dumps(result, indent=1))
    with (state / "runs.jsonl").open("a") as f:
        f.write(json.dumps(result) + "\n")
    if a.record:
        from mlopslab.evidence import record

        runs = [json.loads(x) for x in (state / "runs.jsonl").read_text().splitlines()]
        outage = next((r for r in runs if r["outage"]["requests"]), runs[0])
        updates = [u for r in runs for u in r["updates"]]
        record("C08.1", "edge_node", {
            "runs": len(runs), "requests": sum(r["requests"] for r in runs),
            "local_p50_ms": outage["local_p50_ms"], "local_p95_ms": outage["local_p95_ms"],
            "outage": outage["outage"], "spool": outage["spool"],
            "delivery_complete": all(r["delivery_complete"] for r in runs),
            "duplicate_writes_absorbed": result["duplicate_writes_absorbed"],
            "updates": updates, "update_outcomes": sorted({u["status"] for u in updates}),
            "serving_version_at_end": node.version}, route="cpu")
    return result


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("publish")
    p.add_argument("--model", required=True)
    p.add_argument("--version", type=int, required=True)
    p.add_argument("--tamper", action="store_true")
    p.add_argument("--channel", default="edge-channel")
    r = sub.add_parser("run")
    r.add_argument("--results", default="http://localhost:9301")
    r.add_argument("--channel", default="edge-channel")
    r.add_argument("--state", default="edge-state")
    r.add_argument("--requests", type=int, default=600)
    r.add_argument("--outage", default="", help="a:b cuts the uplink for requests a..b-1")
    r.add_argument("--update-at", type=int, default=-1)
    r.add_argument("--spool-max", type=int, default=1000)
    r.add_argument("--prefix", default=f"edge-{int(time.time())}")
    r.add_argument("--record", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "publish":
        publish(Path(a.channel), Path(a.model), a.version, a.tamper)
    else:
        res = run(a)
        return 0 if res["delivered_everything_kept"] else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
