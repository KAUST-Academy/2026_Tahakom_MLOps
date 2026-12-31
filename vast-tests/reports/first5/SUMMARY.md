# Test run first5

| GPUs | Driver | CPUs | RAM | Free disk | Docker | OS |
|---|---|---|---|---|---|---|
| 2 NVIDIA GeForce RTX 4090 | 580.95.05 | 46 | 98 GB | 609 GB | 28.1.1 | Ubuntu 22.04.5 LTS |

| Lab | Result | Passed | Failed | Skipped | Peak GPU GB | Report |
|---|---|---|---|---|---|---|
| SETUP Vast.ai VM, 2 x RTX 4090 | PASSED | 2 | 0 | 0 | 0.0 | [SETUP.md](SETUP.md) |
| C01.1 GPU container isolation | FAILED | 13 | 2 | 0 | 0.5 | [C01.1.md](C01.1.md) |
| C01.2 GPU platform evidence | FAILED | 11 | 2 | 0 | 2.1 | [C01.2.md](C01.2.md) |
| C02.1 Reproducible pipeline | FAILED | 5 | 3 | 0 | 0.4 | [C02.1.md](C02.1.md) |
| C02.2 Invalid data quarantine | PASSED | 5 | 0 | 0 | 0.0 | [C02.2.md](C02.2.md) |
| C03.1 Training, HPO and recovery | FAILED | 3 | 7 | 1 | 1.1 | [C03.1.md](C03.1.md) |

## Every step that failed

| Lab | Step | What | Result | Expected problem |
|---|---|---|---|---|
| C01.1 | 1.4b | Controlled failure, as in the README (--device) | FAIL | With --device the NVIDIA_REQUIRE_CUDA check may be skipped: the README would need --gpus all |
| C01.1 | 1.4c | Controlled failure with --gpus all | FAIL | **no, new** |
| C01.2 | 1c | Live report from DCGM | FAIL | SM_ACTIVE is documented for data center GPUs only |
| C01.2 | 3 | Storage Job | FAIL | **no, new** |
| C02.1 | 3b | Airflow | FAIL | **no, new** |
| C02.1 | 4b | The same through Kafka | FAIL | **no, new** |
| C02.1 | 4c | Kafka topic in the cluster, as in the README | FAIL | the repo has no Kafka cluster named course, only topics for it |
| C03.1 | 1 | DDP and FSDP2 on both GPUs, small model | FAIL | **no, new** |
| C03.1 | 1b | DistilBERT with DDP, bf16 | FAIL | **no, new** |
| C03.1 | 1c | DistilBERT with FSDP2, bf16 | FAIL | **no, new** |
| C03.1 | 1e | DistilBERT in the cluster, DDP and FSDP2 | FAIL | **no, new** |
| C03.1 | 2b | Parallel HPO in the cluster | FAIL | **no, new** |
| C03.1 | 3 | Kill a worker, resume | FAIL | failed in a sandbox with torch 2.16: Gloo connectFullMesh failed after the restart |
| C03.1 | 3b | Kill and resume in the GPU image (torch 2.7.1) | FAIL | **no, new** |
