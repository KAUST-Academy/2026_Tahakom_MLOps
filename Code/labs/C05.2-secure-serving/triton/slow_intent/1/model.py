# Tahakom MLOps course v6.5
"""10 ms per batch, whatever its size: the queue, not the model, decides the latency (C05.2 Step 3)."""
import time

import triton_python_backend_utils as pb_utils


class TritonPythonModel:
    def execute(self, requests):
        time.sleep(0.010)
        return [pb_utils.InferenceResponse(output_tensors=[
            pb_utils.Tensor("y", pb_utils.get_input_tensor_by_name(r, "x").as_numpy())]) for r in requests]
