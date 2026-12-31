# Tahakom MLOps course v6.4
"""Ray Serve deployment of the same ONNX model with @serve.batch.

    serve run ray.app:app                         # local, from labs/C05.1-serving-platforms
    curl -X POST localhost:8000/ -d '{"text": "I lost my card"}'

Batching is code here (decorator), configuration in Triton. Count the lines.
"""
import os

import numpy as np
from ray import serve
from starlette.requests import Request

from mlopslab import INTENTS
from mlopslab.infer import OnnxIntentModel


@serve.deployment(num_replicas=int(os.environ.get("RAY_REPLICAS", "2")),
                  ray_actor_options={"num_cpus": 1},
                  max_ongoing_requests=64)
class IntentClassifier:
    def __init__(self, model_path: str):
        self.model = OnnxIntentModel(model_path, threads=1)

    @serve.batch(max_batch_size=32, batch_wait_timeout_s=0.002)
    async def classify(self, texts: list[str]) -> list[dict]:
        probs = self.model.logits(texts)
        p = np.exp(probs - probs.max(1, keepdims=True))
        p /= p.sum(1, keepdims=True)
        return [{"intent": INTENTS[int(r.argmax())], "confidence": round(float(r.max()), 4)} for r in p]

    async def __call__(self, request: Request) -> dict:
        body = await request.json()
        return await self.classify(body["text"])


app = IntentClassifier.bind(os.environ.get("MODEL_PATH", "../../artifacts/candidates/baseline/model.onnx"))
