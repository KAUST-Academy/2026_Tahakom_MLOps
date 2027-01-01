#!/usr/bin/env python3
# Tahakom MLOps course v6.5
"""Closed-loop concurrency sweep against any of the three platforms (or the reference server).

    python bench/load.py --target triton --url http://localhost:8000 --out results/triton.json
    python bench/load.py --target kserve --url http://icop-intent-triton-predictor.team-a --out results/kserve.json
    python bench/load.py --target ray    --url http://localhost:8001 --out results/ray.json
    python bench/load.py --target ref    --url http://localhost:8080 --out results/ref.json

Every target receives the same texts (test split) in the same order, as raw
strings: Triton/KServe via the ensemble (TEXT input, KServe v2 protocol), Ray
and the reference server via JSON. The knee is the highest throughput whose
p99 stays within the SLO.

The measurement settings (levels, seconds, warm-up, repeats, SLO) come from
bench/protocol.yaml, and every result carries that file's hash, the digest of
the model the platform serves (--model-file) and the conditions you declare
(--cpus, --gpu, --replicas, --network-path). compare.py ranks only like with like.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import statistics
import time
from pathlib import Path

import httpx
from mlopslab import INTENTS
from mlopslab.percentiles import nearest_rank
import yaml

from mlopslab.data import file_digest, load_split

ROOT = Path(__file__).resolve().parents[3]


def request_for(target: str, text: str) -> tuple[str, dict]:
    if target in ("triton", "kserve"):
        return "/v2/models/icop_intent/infer", {
            "inputs": [{"name": "TEXT", "shape": [1, 1], "datatype": "BYTES", "data": [text]}],
            "outputs": [{"name": "logits"}]}
    if target == "ray":
        return "/", {"text": text}
    return "/v1/predict", {"texts": [text]}


async def level(client: httpx.AsyncClient, target: str, url: str, texts: list[str], conc: int, seconds: float):
    lat, errors, done = [], 0, 0
    stop = time.perf_counter() + seconds
    idx = 0

    async def worker():
        nonlocal errors, done, idx
        while time.perf_counter() < stop:
            path, body = request_for(target, texts[idx % len(texts)])
            idx += 1
            t0 = time.perf_counter()
            try:
                r = await client.post(url + path, json=body)
                ok = valid_prediction(target, r)
            except httpx.HTTPError:
                ok = False
            lat.append((time.perf_counter() - t0) * 1000)
            done += 1
            errors += not ok

    t0 = time.perf_counter()
    await asyncio.gather(*[worker() for _ in range(conc)])
    wall = time.perf_counter() - t0
    lat.sort()
    q = lambda p: nearest_rank(lat, p) if lat else float("nan")  # noqa: E731
    return {"concurrency": conc, "requests": done, "throughput_rps": round(done / wall, 1),
            "p50_ms": round(q(0.50), 2), "p95_ms": round(q(0.95), 2), "p99_ms": round(q(0.99), 2),
            "mean_ms": round(statistics.mean(lat), 2) if lat else None, "error_rate": round(errors / max(done, 1), 4)}


async def sweep(client, a, texts, levels, seconds) -> tuple[list[dict], dict | None]:
    rows = []
    for c in levels:
        r = await level(client, a.target, a.url, texts, c, seconds)
        rows.append(r)
        print(f"c={c:3d}  {r['throughput_rps']:8.1f} rps  p50 {r['p50_ms']:7.2f}  p95 {r['p95_ms']:7.2f}  "
              f"p99 {r['p99_ms']:7.2f} ms  err {r['error_rate']:.3f}")
    ok = [r for r in rows if r["p99_ms"] <= a.slo_ms and r["error_rate"] < a.max_error_rate]
    return rows, (max(ok, key=lambda r: r["throughput_rps"]) if ok else None)


async def main_async(a) -> dict:
    texts = load_split("test", ROOT / "data/fixtures").text.tolist()
    limits = httpx.Limits(max_connections=max(a.levels) + 8, max_keepalive_connections=max(a.levels) + 8)
    runs = []
    async with httpx.AsyncClient(timeout=10, limits=limits) as client:
        await level(client, a.target, a.url, texts, 2, a.warmup_s)          # warm-up, discarded
        for i in range(a.repeats):
            print(f"repeat {i + 1}/{a.repeats}")
            rows, knee = await sweep(client, a, texts, a.levels, a.seconds)
            runs.append({"rows": rows, "knee": knee})
    knees = sorted((r["knee"] for r in runs if r["knee"]), key=lambda k: k["throughput_rps"])
    knee = knees[len(knees) // 2] if knees else None                     # median of the repeats
    return {"target": a.target, "url": a.url, "slo_ms": a.slo_ms, "seconds_per_level": a.seconds,
            "rows": runs[-1]["rows"], "runs": runs, "knee": knee,
            "knee_rps_min_max": [knees[0]["throughput_rps"], knees[-1]["throughput_rps"]] if knees else None}


def valid_prediction(target, response):
    """Check the single-item contract for the requested serving backend."""
    if response.status_code != 200:
        return False
    try:
        body = response.json()
    except (ValueError, UnicodeError):
        return False
    if not isinstance(body, dict) or "error" in body:
        return False

    def numeric(x):
        return type(x) in (int, float) and -1e38 <= x <= 1e38

    if target in ("triton", "kserve"):
        outputs = body.get("outputs")
        if not isinstance(outputs, list):
            return False
        logits = [v for v in outputs if isinstance(v, dict) and v.get("name") == "logits"]
        if len(logits) != 1:
            return False
        tensor = logits[0]
        values = tensor.get("data")
        return (tensor.get("shape") == [1, len(INTENTS)] and tensor.get("datatype") == "FP32"
                and isinstance(values, list) and len(values) == len(INTENTS) and all(map(numeric, values)))
    if target == "ref":
        preds = body.get("predictions")
        if not (isinstance(preds, list) and len(preds) == 1 and isinstance(preds[0], dict)
                and all(isinstance(body.get(k), str) and body[k].strip() for k in ("model_version", "trace_id"))):
            return False
        body = preds[0]
    elif target != "ray":
        return False
    return (body.get("intent") in INTENTS and numeric(body.get("confidence"))
            and 0 <= body["confidence"] <= 1)


async def fixed_rate(client, target, url, texts, rate=100, seconds=300):
    """Time each request from its scheduled arrival, including client-side queueing."""
    start = time.perf_counter()
    async def send(i, due):
        path, data = request_for(target, texts[i % len(texts)])
        sent = time.perf_counter() - start
        try:
            response = await client.post(url.rstrip("/") + path, json=data)
            ok = valid_prediction(target, response)
        except httpx.HTTPError:
            ok = False
        return sent, ok, (time.perf_counter() - due)*1000

    tasks = []
    for i in range(rate*seconds):
        due = start + i/rate
        await asyncio.sleep(max(0, due-time.perf_counter()))
        tasks.append(asyncio.create_task(send(i, due)))
    rows = await asyncio.gather(*tasks)
    values = sorted(ms for _, ok, ms in rows if ok)
    p95 = nearest_rank(values, .95)
    errors = len(rows)-len(values)
    return dict(target=target, url=url, duration_s=seconds, offered_rps=rate, requests=len(rows),
                errors=errors, sent_in_window=sum(t<seconds for t,_,_ in rows), p95_ms=p95,
                passed=errors == 0 and rows[-1][0] < seconds and p95 <= 100)


async def acceptance(a):
    texts = load_split("test", ROOT / "data/fixtures").text.tolist()
    async with httpx.AsyncClient(timeout=10) as client:
        return await fixed_rate(client, a.target, a.url, texts)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", choices=["triton", "kserve", "ray", "ref"], required=True)
    ap.add_argument("--url", required=True)
    ap.add_argument("--protocol", default=str(Path(__file__).with_name("protocol.yaml")))
    ap.add_argument("--model-file", default=str(ROOT / "artifacts/candidates/baseline/model.onnx"),
                    help="the ONNX file this platform serves (Triton: model_repository/icop_intent_onnx/1/model.onnx)")
    ap.add_argument("--model-digest", help="instead of --model-file when the client cannot read the file (in-cluster)")
    ap.add_argument("--cpus", default="2", help="declared CPU limit of the server (docker --cpus, k8s limits, taskset)")
    ap.add_argument("--gpu", default="none", help='declared GPU of the server, e.g. "1 x L4"')
    ap.add_argument("--replicas", type=int, default=2, help="declared replicas or instances")
    ap.add_argument("--network-path", choices=["localhost", "cluster-ip", "port-forward", "ingress"], default="localhost")
    ap.add_argument("--quick", action="store_true", help="one repeat, 5 s per level: rehearsal only, not comparable")
    ap.add_argument("--out", required=True)
    ap.add_argument("--acceptance", action="store_true", help="Capstone: 100 req/s for 300 seconds")
    a = ap.parse_args()
    if a.acceptance:
        if a.quick or a.gpu != "1 x L4" or a.network_path == "port-forward":
            ap.error('Use --gpu "1 x L4" on a verified L4 endpoint without --quick or port-forward.')
        digest = a.model_digest or file_digest(a.model_file)
        result = asyncio.run(acceptance(a))
        result.update(gpu=a.gpu, model_digest=digest, network_path=a.network_path)
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(json.dumps(result, indent=2))
        print(json.dumps(result, indent=2))
        raise SystemExit(0 if result["passed"] else 1)
    raw = Path(a.protocol).read_bytes()
    proto = yaml.safe_load(raw)
    a.levels, a.seconds = proto["client"]["levels"], proto["client"]["seconds_per_level"]
    a.warmup_s, a.repeats = proto["client"]["warmup_s"], proto["client"]["repeats"]
    a.slo_ms, a.max_error_rate = proto["slo"]["p99_ms"], proto["slo"]["max_error_rate"]
    if a.quick:
        a.seconds, a.repeats, a.warmup_s = 5, 1, 3
    res = asyncio.run(main_async(a))
    res.update({"protocol": {"file": Path(a.protocol).name, "version": proto["version"],
                             "sha256": hashlib.sha256(raw).hexdigest()[:16], "quick": a.quick},
                "model_digest": a.model_digest or file_digest(a.model_file),
                "conditions": {"cpus": a.cpus, "gpu": a.gpu, "replicas": a.replicas, "network_path": a.network_path,
                               "batching": proto["batching"], "levels": a.levels, "seconds_per_level": a.seconds,
                               "repeats": a.repeats}})
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(res, indent=2))
    k = res["knee"]
    print(f"knee (p99 <= {a.slo_ms} ms, median of {a.repeats}): "
          + (f"c={k['concurrency']} at {k['throughput_rps']} rps" if k else "none"))


if __name__ == "__main__":
    main()
