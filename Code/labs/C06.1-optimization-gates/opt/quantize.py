#!/usr/bin/env python3
# Tahakom MLOps course v6.7
"""Static INT8 (QDQ) quantization with two calibration sets, evaluated against FP32.

    python opt/quantize.py --model ../../artifacts/candidates/baseline/model.onnx --out results/quant

Recipes:
  indomain     300 validation messages, as served (short, mixed English/Arabic)
  indomain_all same calibration, embedding table quantized too (4x smaller file)
  mismatched   300 "call transcripts" built by concatenating 10 messages each:
               the wrong length distribution, so activation ranges are calibrated
               for long averaged inputs and short real messages get distorted
Each recipe writes <out>/<recipe>/model.int8.onnx, recipe.json (algorithm,
calibration hash, excluded nodes, versions) and eval.json (overall/per-class F1,
KL to FP32, disagreement). The test split is used only for evaluation.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import onnxruntime as ort
from onnxruntime.quantization import (
    CalibrationDataReader,
    CalibrationMethod,
    QuantFormat,
    QuantType,
    quantize_static,
)
from onnxruntime.quantization.shape_inference import quant_pre_process
from sklearn.metrics import f1_score

from mlopslab import INTENTS
from mlopslab.data import file_digest, frame_digest, load_split
from mlopslab.metrics import macro_f1, softmax
from mlopslab.text import encode_batch

ROOT = Path(__file__).resolve().parents[3]
def embedding_nodes(model_path: str) -> list[str]:
    """Gather nodes reading an initializer = embedding lookups; kept in FP32 (a gather, not compute)."""
    import onnx

    g = onnx.load(model_path).graph
    inits = {i.name for i in g.initializer}
    return [n.name for n in g.node if n.op_type == "Gather" and n.input and n.input[0] in inits]


class Reader(CalibrationDataReader):
    def __init__(self, texts: list[str], bs: int = 32):
        self.batches = iter([encode_batch(texts[i:i + bs]) for i in range(0, len(texts), bs)])

    def get_next(self):
        return next(self.batches, None)


def calibration_texts(recipe: str) -> list[str]:
    val = load_split("val", ROOT / "data/fixtures").text.tolist()
    if recipe in ("indomain", "indomain_all"):
        return val[:300]
    if recipe == "mismatched":
        return [" ".join(val[i:i + 10]) for i in range(0, 3000, 10)][:300]
    raise ValueError(recipe)


def evaluate(model: str, ref_logits: np.ndarray, enc: dict, y: np.ndarray) -> dict:
    lg = ort.InferenceSession(model, providers=["CPUExecutionProvider"]).run(["logits"], enc)[0]
    pred, ref_pred = lg.argmax(1), ref_logits.argmax(1)
    p, q = softmax(ref_logits), softmax(lg)
    kl = float(np.mean(np.sum(p * (np.log(p + 1e-12) - np.log(q + 1e-12)), axis=1)))
    per_class = f1_score(y, pred, average=None, labels=list(range(len(INTENTS))), zero_division=0)
    return {"macro_f1": round(macro_f1(y, pred), 4), "per_class_f1": dict(zip(INTENTS, per_class.round(4).tolist())),
            "mean_kl_to_fp32": round(kl, 5), "disagreement_vs_fp32": round(float((pred != ref_pred).mean()), 4),
            "model_digest": file_digest(model), "size_bytes": Path(model).stat().st_size}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=str(ROOT / "artifacts/candidates/baseline/model.onnx"))
    ap.add_argument("--recipes", nargs="+", default=["indomain", "indomain_all", "mismatched"])
    ap.add_argument("--out", default="results/quant")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    pre = out / "model.pre.onnx"
    quant_pre_process(a.model, str(pre))
    exclude = embedding_nodes(str(pre))
    test = load_split("test", ROOT / "data/fixtures")
    y = test.intent.map({k: i for i, k in enumerate(INTENTS)}).to_numpy()
    enc = encode_batch(test.text.tolist())
    ref = ort.InferenceSession(a.model, providers=["CPUExecutionProvider"]).run(["logits"], enc)[0]
    fp32 = evaluate(a.model, ref, enc, y)
    (out / "fp32_eval.json").write_text(json.dumps(fp32, indent=2))
    print(f"fp32        F1 {fp32['macro_f1']:.4f}  size {fp32['size_bytes'] / 1e6:.1f} MB")
    for r in a.recipes:
        texts = calibration_texts(r)
        d = out / r
        d.mkdir(exist_ok=True)
        q = d / "model.int8.onnx"
        quantize_static(str(pre), str(q), Reader(texts), quant_format=QuantFormat.QDQ,
                        activation_type=QuantType.QUInt8, weight_type=QuantType.QInt8,
                        calibrate_method=CalibrationMethod.MinMax,
                        nodes_to_exclude=[] if r == "indomain_all" else exclude, per_channel=False)
        recipe = {"recipe": r, "algorithm": "ORT static QDQ, MinMax, activations uint8, weights int8 per-tensor",
                  "calibration_rows": len(texts),
                  "calibration_hash": "sha256:" + hashlib.sha256("\n".join(texts).encode()).hexdigest(),
                  "calibration_source": "val split" + (" concatenated x10" if r == "mismatched" else ""),
                  "excluded_nodes": [] if r == "indomain_all" else exclude, "fp32_model_digest": file_digest(a.model),
                  "test_digest": frame_digest(test), "onnxruntime": ort.__version__}
        ev = evaluate(str(q), ref, enc, y)
        (d / "recipe.json").write_text(json.dumps(recipe, indent=2))
        (d / "eval.json").write_text(json.dumps(ev, indent=2))
        print(f"{r:11} F1 {ev['macro_f1']:.4f}  disagree {ev['disagreement_vs_fp32']:.4f}  "
              f"KL {ev['mean_kl_to_fp32']:.5f}  size {ev['size_bytes'] / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
