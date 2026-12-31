# SETUP Vast.ai VM, 2 x RTX 4090: PASSED

Run second, 14 min. Code: b7dbeeb test: runners for the fixed labs.

| GPUs | Driver | CPUs | RAM | Free disk | Docker | OS |
|---|---|---|---|---|---|---|
| 2 NVIDIA GeForce RTX 4090 | 580.95.05 | 46 | 98 GB | 609 GB | 28.1.1 | Ubuntu 22.04.5 LTS |

Peak GPU memory: **0.0 GB** on one GPU, fits a 24 GB card. vLLM reserves a fixed share of the card, so its number follows the card's size.

| Step | What | Result | Seconds | Peak GB, GPU 0 / 1 | Note |
|---|---|---|---|---|---|
| 7 | Course image (CPU) | PASS | 125 | 0.0 / 0.0 |  |
| 10 | Course GPU image | PASS | 738 | 0.0 / 0.0 |  |

## Results worth keeping

- course image 3.16GB
- GPU image: torch 2.7.1+cu128 12.8 2 onnxruntime 1.24.4 ['TensorrtExecutionProvider', 'CUDAExecutionProvider', 'CPUExecutionProvider'], 10.6GB
