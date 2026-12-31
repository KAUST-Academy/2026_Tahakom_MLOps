# SETUP Vast.ai VM, 2 x RTX 4090: PASSED

Run next5c, 0 min. Code: e2a8302 test: judge and Model Analyzer.

| GPUs | Driver | CPUs | RAM | Free disk | Docker | OS |
|---|---|---|---|---|---|---|
| 2 NVIDIA GeForce RTX 4090 | 580.95.05 | 46 | 98 GB | 609 GB | 28.1.1 | Ubuntu 22.04.5 LTS |

Peak GPU memory: **0.0 GB** on one GPU, fits a 24 GB card. vLLM reserves a fixed share of the card, so its number follows the card's size.

| Step | What | Result | Seconds | Peak GB, GPU 0 / 1 | Note |
|---|---|---|---|---|---|
| 13 | Model: ALLaM-7B | PASS | 49 | 0.0 / 0.0 |  |
