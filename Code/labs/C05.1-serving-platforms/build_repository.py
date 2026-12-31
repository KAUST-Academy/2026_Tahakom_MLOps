#!/usr/bin/env python3
"""Assemble the Triton model repository from the reviewed ONNX artifact.

    python build_repository.py --model ../../artifacts/candidates/baseline/model.onnx --device cpu --out model_repository
    python build_repository.py --model model.onnx --device gpu --trt --out model_repository

Produces:
    model_repository/icop_intent_onnx/{config.pbtxt, 1/model.onnx}
    model_repository/icop_tokenizer/{config.pbtxt, 1/model.py, 1/course_text.py}
    model_repository/icop_intent/{config.pbtxt, 1/}          (ensemble: TEXT in, logits out)
    model_repository/REPOSITORY.json                          (identities for evidence)
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
from pathlib import Path

from mlopslab import MAX_LEN, VOCAB_BUCKETS
from mlopslab.data import file_digest

HERE = Path(__file__).parent
TRT = """optimization { execution_accelerators { gpu_execution_accelerator: [ {
  name: "tensorrt"
  parameters { key: "precision_mode" value: "FP16" }
  parameters { key: "max_workspace_size_bytes" value: "1073741824" }
  parameters { key: "trt_engine_cache_enable" value: "1" }
  parameters { key: "trt_engine_cache_path" value: "/tmp/trt-cache" }
} ] } }
"""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--device", choices=["cpu", "gpu"], default="cpu")
    ap.add_argument("--trt", action="store_true", help="GPU only: TensorRT execution accelerator")
    ap.add_argument("--instances", type=int, default=2)
    ap.add_argument("--batching", help="file whose dynamic_batching block replaces the default (C05.2: triton/priority.pbtxt)")
    ap.add_argument("--out", default="model_repository")
    a = ap.parse_args()
    out = Path(a.out)
    shutil.rmtree(out, ignore_errors=True)
    shutil.copytree(HERE / "triton", out, ignore=shutil.ignore_patterns(".gitkeep", "__pycache__"))
    (out / "icop_intent_onnx" / "1").mkdir(parents=True, exist_ok=True)
    shutil.copy(a.model, out / "icop_intent_onnx" / "1" / "model.onnx")

    cfg = out / "icop_intent_onnx" / "config.pbtxt"
    text = cfg.read_text()
    kind = "KIND_GPU" if a.device == "gpu" else "KIND_CPU"
    text = re.sub(r"instance_group \[.*?\]\s*(#.*)?\n", f"instance_group [ {{ count: {a.instances}, kind: {kind} }} ]\n", text)
    if a.batching:
        block = Path(a.batching).read_text()
        block = block[block.index("dynamic_batching {"):].rstrip() + "\n"
        text, n = re.subn(r"dynamic_batching \{.*?\n\}\n", lambda _: block, text, flags=re.S)
        assert n == 1, "no dynamic_batching block in config.pbtxt"
    if a.trt:
        text += TRT
    cfg.write_text(text)

    # Standalone tokenizer for the Python backend (no package import inside Triton).
    src = (Path(__import__("mlopslab").__file__).parent / "text.py").read_text()
    src = src.replace("from . import MAX_LEN, VOCAB_BUCKETS", f"MAX_LEN = {MAX_LEN}\nVOCAB_BUCKETS = {VOCAB_BUCKETS}")
    (out / "icop_tokenizer" / "1" / "course_text.py").write_text(src)
    (out / "icop_intent" / "1").mkdir(parents=True, exist_ok=True)

    ident = {"onnx_digest": file_digest(out / "icop_intent_onnx" / "1" / "model.onnx"), "device": a.device,
             "tensorrt": a.trt, "configs": {p.parent.name: file_digest(p) for p in out.glob("*/config.pbtxt")}}
    (out / "REPOSITORY.json").write_text(json.dumps(ident, indent=2))
    print(json.dumps(ident, indent=2))


if __name__ == "__main__":
    main()
