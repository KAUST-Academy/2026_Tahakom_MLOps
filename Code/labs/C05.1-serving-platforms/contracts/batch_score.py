#!/usr/bin/env python3
# Tahakom MLOps course v6.6
"""Batch contract: score a whole parquet file offline, idempotently.

    python contracts/batch_score.py --input ../../data/fixtures/test.parquet --out results/scored.parquet \
        --target triton --url http://localhost:8000 --batch 64

Output carries model identity and an input digest; re-running with the same
input and model version rewrites an identical file (same output digest).
The batch path uses large batches and no per-request deadline: throughput, not latency.
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import httpx
import numpy as np
import pandas as pd

from mlopslab import INTENTS
from mlopslab.data import file_digest, frame_digest
from mlopslab.metrics import softmax


def score_triton(client, url: str, texts: list[str]) -> np.ndarray:
    body = {"inputs": [{"name": "TEXT", "shape": [len(texts), 1], "datatype": "BYTES", "data": texts}],
            "outputs": [{"name": "logits"}]}
    r = client.post(f"{url}/v2/models/icop_intent/infer", json=body)
    r.raise_for_status()
    out = r.json()["outputs"][0]
    return np.asarray(out["data"], dtype=np.float32).reshape(out["shape"])


def score_local(model, texts: list[str]) -> np.ndarray:
    return model.logits(texts)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--target", choices=["triton", "local"], default="local")
    ap.add_argument("--url", default="http://localhost:8000")
    ap.add_argument("--model", default="../../artifacts/candidates/baseline/model.onnx")
    ap.add_argument("--model-version", default="1")
    ap.add_argument("--batch", type=int, default=64)
    a = ap.parse_args()
    df = pd.read_parquet(a.input)
    texts = df.text.tolist()
    t0 = time.perf_counter()
    chunks = []
    if a.target == "triton":
        with httpx.Client(timeout=60) as c:
            for i in range(0, len(texts), a.batch):
                chunks.append(score_triton(c, a.url, texts[i:i + a.batch]))
    else:
        from mlopslab.infer import OnnxIntentModel

        model = OnnxIntentModel(a.model)
        for i in range(0, len(texts), a.batch):
            chunks.append(score_local(model, texts[i:i + a.batch]))
    probs = softmax(np.concatenate(chunks))
    out = pd.DataFrame({"message_id": df.message_id, "intent_pred": [INTENTS[i] for i in probs.argmax(1)],
                        "confidence": probs.max(1).round(4), "model_version": a.model_version})
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    out.to_parquet(a.out, index=False)
    meta = {"input_digest": frame_digest(df), "output_digest": file_digest(a.out), "rows": len(out),
            "seconds": round(time.perf_counter() - t0, 2), "rows_per_s": round(len(out) / (time.perf_counter() - t0), 1),
            "model_version": a.model_version, "target": a.target}
    Path(a.out).with_suffix(".json").write_text(json.dumps(meta, indent=2))
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
