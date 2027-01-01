# Tahakom MLOps course v6.5
"""ONNX Runtime wrapper used by the reference server, batch scoring and tests."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import onnxruntime as ort

from . import INTENTS
from .data import file_digest
from .metrics import softmax
from .text import encode_batch


class OnnxIntentModel:
    def __init__(self, path: str | Path, providers: list[str] | None = None, threads: int = 0):
        opts = ort.SessionOptions()
        if threads:
            opts.intra_op_num_threads = threads
        self.path = Path(path)
        self.digest = file_digest(self.path)
        self.session = ort.InferenceSession(
            str(self.path), sess_options=opts, providers=providers or ["CPUExecutionProvider"]
        )

    def logits(self, texts: list[str]) -> np.ndarray:
        feeds = encode_batch(texts)
        return self.session.run(["logits"], feeds)[0]

    def predict(self, texts: list[str]) -> list[dict]:
        probs = softmax(self.logits(texts))
        out = []
        for p in probs:
            k = int(p.argmax())
            out.append({"intent": INTENTS[k], "confidence": round(float(p[k]), 4)})
        return out
