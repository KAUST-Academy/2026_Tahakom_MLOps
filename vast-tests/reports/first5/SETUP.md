# SETUP Vast.ai VM, 2 x RTX 4090: PASSED

Run first5, 13 min. Code: 7d6e1dc test: replace slow downloads, GPU Operator on the GPU node.

| GPUs | Driver | CPUs | RAM | Free disk | Docker | OS |
|---|---|---|---|---|---|---|
| 2 NVIDIA GeForce RTX 4090 | 580.95.05 | 46 | 98 GB | 609 GB | 28.1.1 | Ubuntu 22.04.5 LTS |

Peak GPU memory: **0.0 GB** on one GPU, fits a 24 GB card. vLLM reserves a fixed share of the card, so its number follows the card's size.

| Step | What | Result | Seconds | Peak GB, GPU 0 / 1 | Note |
|---|---|---|---|---|---|
| 10 | Course GPU image | PASS | 773 | 0.0 / 0.0 |  |
| 12 | Models: DistilBERT, Qwen3-0.6B | PASS | 14 | 0.0 / 0.0 |  |

## Results worth keeping

- GPU image: torch 2.16.0+cu132 13.2 2 onnxruntime 1.30.0 ['TensorrtExecutionProvider', 'CUDAExecutionProvider', 'CPUExecutionProvider'], 15.2GB
