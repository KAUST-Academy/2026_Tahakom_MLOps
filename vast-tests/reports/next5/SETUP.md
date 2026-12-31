# SETUP Vast.ai VM, 2 x RTX 4090: PASSED

Run next5, 9 min. Code: e229407 test: reports of the first 5 labs.

| GPUs | Driver | CPUs | RAM | Free disk | Docker | OS |
|---|---|---|---|---|---|---|
| 2 NVIDIA GeForce RTX 4090 | 580.95.05 | 46 | 98 GB | 609 GB | 28.1.1 | Ubuntu 22.04.5 LTS |

Peak GPU memory: **0.0 GB** on one GPU, fits a 24 GB card. vLLM reserves a fixed share of the card, so its number follows the card's size.

| Step | What | Result | Seconds | Peak GB, GPU 0 / 1 | Note |
|---|---|---|---|---|---|
| 11 | Large images: vLLM, Triton, DeepStream | PASS | 547 | 0.0 / 0.0 |  |

## Results worth keeping

- vllm/vllm-openai:v0.27.0: 21.4GB
- nvcr.io/nvidia/tritonserver:26.07-py3: 15.1GB
- nvcr.io/nvidia/tritonserver:26.07-py3-sdk: 14.4GB
- nvcr.io/nvidia/deepstream:8.0-triton-multiarch: 21.2GB
