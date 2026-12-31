# Tahakom MLOps course v6.4
"""Triton Python backend wrapping the course hashing tokenizer.

build_repository.py copies mlopslab/text.py next to this file as `course_text.py`
so the Triton image needs only numpy (already present in the Python backend).
"""
import json

import course_text
import numpy as np
import triton_python_backend_utils as pb_utils


class TritonPythonModel:
    def initialize(self, args):
        self.cfg = json.loads(args["model_config"])

    def execute(self, requests):
        responses = []
        for req in requests:
            raw = pb_utils.get_input_tensor_by_name(req, "TEXT").as_numpy().reshape(-1)
            texts = [t.decode("utf-8") if isinstance(t, bytes) else str(t) for t in raw]
            enc = course_text.encode_batch(texts)
            responses.append(pb_utils.InferenceResponse(output_tensors=[
                pb_utils.Tensor("input_ids", enc["input_ids"].astype(np.int64)),
                pb_utils.Tensor("attention_mask", enc["attention_mask"].astype(np.int64)),
            ]))
        return responses
