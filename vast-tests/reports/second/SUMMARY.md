# Test run second

| GPUs | Driver | CPUs | RAM | Free disk | Docker | OS |
|---|---|---|---|---|---|---|
| 2 NVIDIA GeForce RTX 4090 | 580.95.05 | 46 | 98 GB | 609 GB | 28.1.1 | Ubuntu 22.04.5 LTS |

| Lab | Result | Passed | Failed | Skipped | Peak GPU GB | Report |
|---|---|---|---|---|---|---|
| SETUP Vast.ai VM, 2 x RTX 4090 | PASSED | 2 | 0 | 0 | 0.0 | [SETUP.md](SETUP.md) |
| C01.1 GPU container isolation | PASSED | 14 | 0 | 0 | 0.5 | [C01.1.md](C01.1.md) |
| C01.2 GPU platform evidence | PASSED | 13 | 0 | 0 | 2.1 | [C01.2.md](C01.2.md) |
| C02.1 Reproducible pipeline | PASSED | 8 | 0 | 0 | 0.4 | [C02.1.md](C02.1.md) |
| C03.1 Training, HPO and recovery | FAILED | 10 | 1 | 0 | 3.6 | [C03.1.md](C03.1.md) |

## Every step that failed

| Lab | Step | What | Result | Expected problem |
|---|---|---|---|---|
| C03.1 | 2b | Parallel HPO in the cluster | FAIL | **no, new** |
