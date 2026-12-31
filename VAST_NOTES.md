# Vast.ai test notes

VM: 2 x RTX 4090, modified cards with 48 GB each; the reports say what fits 24 GB. Status words: **confirmed** = checked by running code or reading the exact lines;
**check on VM** = from reading only.

## Changes made

| Date | Lab | File | Change |
|---|---|---|---|
| 31 Dec | - | `vast-tests/`, `VAST_NOTES.md` | added for the tests, removed by the cleaning commit |
| 31 Dec | C01.2 | `workloads/util-pods.yaml`, README, lab PDF source | the empty `gpu-load` ConfigMap is gone, the Jobs run the real script |
| 31 Dec | C01.2 | `manifests/io-bench-job.yaml`, README | storage class filled in by the README, no longer fixed to `gp3` |
| 31 Dec | C03.1 | `train/train.py` | FSDP2 + DistilBERT no longer hangs at the evaluation |
| 31 Dec | C03.1 | `manifests/ddp-single-node.yaml` | 3 CPU / 12Gi (fits the quota), checkpoint every 20 steps, one Job name per strategy |
| 31 Dec | C03.1 | `manifests/course-assets.yaml` (new), README | how to build the GPU image, fill the model volume and run both strategies |
| 31 Dec | platform | `helm-values/gpu-operator.yaml` | metric `DCGM_FI_DEV_CLOCK_THROTTLE_REASONS` renamed to `DCGM_FI_DEV_CLOCKS_EVENT_REASONS`: the old name stops dcgm-exporter 4.8 |
| 31 Dec | image | `Dockerfile.gpu` | torch and torchvision stay at the base image's version (pip had installed torch 2.16 and broken torchvision), `onnxruntime-gpu<1.27` |
| 31 Dec | C01.1 | README Step 1.4, 4 | the `NVIDIA_REQUIRE_CUDA` check needs `--gpus`, not the CDI `--device`; time slicing counts per GPU |
| 31 Dec | C01.2 | `manifests/io-bench-job.yaml` | CPU limit added: the namespace default of 1 refused the Job |
| 31 Dec | C01.2 | `tools/util_report.py`, `tools/showback.py`, README | without `SM_ACTIVE` (GeForce, RTX): power draw instead, busy hours `n/a` |
| 31 Dec | C02.1 | `streaming/kafka-cluster.yaml` (new), `topic.yaml`, README, `capstone/deploy/platform/kafka-topics.yaml` | the Kafka cluster `course-kafka` exists, the topics belong to it |
| 31 Dec | C02.1 | `streaming/ingest.py` | the Kafka consumer waits until it has joined its group |
| 31 Dec | C03.1 | `train/train.py` | throughput numbers are reduced on the GPU (NCCL refuses CPU tensors); a restart no longer reads the dead attempt's addresses |
| 31 Dec | C03.1 | `train/hpo.py`, `manifests/hpo-workers.yaml` | `postgresql+psycopg2://` (SQLAlchemy 2.1 changed its default driver), the workers retry when both create the tables |
| 31 Dec | C03.1 | `manifests/ddp-single-node.yaml` | CPU limit added: the namespace default of 1 refused the Job |
| 31 Dec | C01.2 | `tools/util_report.py`, `tools/showback.py`, README | the exporter's own pod is no longer listed as a workload; note on `tiny` and `onesm` |
| 31 Dec | C03.1 | README Step 2 | the command that copies the PostgreSQL secret can be repeated |
| 31 Dec | C01.1 to C03.1 | the five READMEs | requirements, tested machine, time per step; the cluster commands of C03.1 Steps 2 and 3 written out |
| 31 Dec | C05.1 | `kserve/bench-pod.yaml` (new), README Step 3 | the load generator pod is allowed in team-a and has its own 2 CPUs |
| 31 Dec | C05.1 | README Step 2, `bench/load.py`, `compare.py` | GPU sweep for Triton; the GPU is declared, so a GPU run is not ranked against a CPU run |
| 31 Dec | C05.2 | `tools/triton_priority.py` (new), C05.1 `build_repository.py --batching`, README Step 3 | tier 1 and tier 2 priorities inside Triton, REJECT against DELAY |
| 31 Dec | C05.2 | `envoy-gateway/`, `tools/security_matrix.py --envoy`, README Step 2 | the login keys come from a ConfigMap, the network policy lets Envoy's proxies in, test for the direct call |
| 31 Dec | C03.2 | `eval/judge.py` | Qwen3 no longer spends its 8 tokens on thinking (every verdict was a tie); answers that cannot be read are counted |
| 31 Dec | C04.1 | README, act commands | `host.docker.internal` on Linux |
| 31 Dec | C04.2 | README Step 3 | how to skip Argo CD's 3-minute poll |
| 31 Dec | C05.1 | `triton/icop_intent_onnx/config.pbtxt` | warm-up with ids inside the vocabulary: on the CPU Triton and KServe did not start |
| 31 Dec | C05.2 | `triton/ma.yaml`, README Step 1 | Model Analyzer in Docker launch mode, on a repository it can search |
| 31 Dec | C05.2 | `triton/slow_intent/` (new), `tools/triton_priority.py`, README Step 3 | priorities against a 10 ms model: the real one is too fast for a queue |
| 31 Dec | C03.2 to C05.2 | the five READMEs | requirements, tested machine, time per step, measured results |

The lab PDFs are not rebuilt yet: `LaTeX/build.sh` does that from the sources.

## To write when a lab is clean

In the README of each lab, from its report: what it needs (GPUs, memory, driver and CUDA, disk), how long each step takes,
and the machine it was tested on. Only measured numbers.

## Tag, after each part

The tag keeps the scripts, these notes and the reports, also after the cleaning commit.

```powershell
git add -f vast-tests/reports/first5/*.md
git commit -m "test: reports of the first 5 labs"
git push
git tag -a tested-4090-part1 -m "C01.1, C01.2, C02.1, C02.2, C03.1 tested on 2 x RTX 4090 (Vast.ai)"
git push origin tested-4090-part1
```

Part 2 (C03.2, C04.1, C04.2, C05.1, C05.2): reports `next5`, `next5b`, `next5c`, tag `tested-4090-part2`.

## Cleaning commit, when all labs are clean

```powershell
git rm -r vast-tests VAST_NOTES.md
git commit -m "chore: remove the Vast.ai test files"
git push
```

## Setup

- The GPU route expects AWS EKS. On the VM: a kind cluster that sees the real GPUs (`nvkind`), same registry and names. Check on VM.
- `course-assets` and `c071-adapters` volumes are used but created nowhere (C03.1, C07.1, X2). Confirmed.
- `Dockerfile.gpu`: `onnxruntime-gpu` is not pinned; from 1.27 it needs CUDA 13, the image has 12.8. Pin `<1.27`. Check on VM.
- `versions.env` says `DCGM_EXPORTER=4.4.0-4.6.0`, the GPU Operator v26.3.0 installs 4.5.1-4.8.0. Nothing reads the line. Confirmed.
- Ubuntu 22.04 has Python 3.10, the course needs 3.11 or newer. `setup.sh` installs 3.12.

## To fix, per lab

| Lab | Step | Problem | Status |
|---|---|---|---|
| C01.1 | 1.4 | `--device` may skip the `NVIDIA_REQUIRE_CUDA` check: use `--gpus all` | check on VM |
| C01.1 | 4 | 2 GPUs: allocatable goes 2 -> 8, not 1 -> 4; the 4 pods can land on two UUIDs | check on VM |
| C01.2 | 1 | `util-pods.yaml` overwrites the `gpu-load` script with a comment: the Jobs do nothing | confirmed |
| C01.2 | 1 | live `SM_ACTIVE` is for data center GPUs: use power draw, as in OWN_GPU.md. The exporter on the 4090 says "Profiling is not supported" | confirmed |
| C01.2 | 3 | storage class `gp3` is AWS only | confirmed |
| C03.1 | 1 | FSDP2 + DistilBERT hangs at the evaluation. Fix tested on 2 CPU processes | confirmed |
| C03.1 | 1, 3 | the Job asks 8 CPU / 32Gi, team-a's quota is 4 / 16Gi | confirmed |
| C03.1 | 3 | 92 steps in total, `--ckpt-every 100`: no checkpoint is ever saved | confirmed |
| C03.1 | 3 | restart fails with `Gloo connectFullMesh failed` on torch 2.16 (README command too), 4 of 4 tries in a cloud sandbox | check on VM |
| C05.1 | 2 | GPU route: `docker run` has no `--gpus`; Ray code is CPU only | confirmed |
| C05.2 | 1 | Model Analyzer: `ma.yaml` uses local mode, the sdk image needs docker mode | check on VM |
| C05.2 | 3 | nothing in the lab sends Triton a priority | confirmed |
| C06.1 | 1 | Triton 26.07's TensorRT provider ignores `precision_mode: FP16` (TensorRT 11, networks are strongly typed) | seen in the C05.1 log |
| C06.1 | 1 | TensorRT is not in the course GPU image; the ladder does not notice a fallback | check on VM |
| C06.2 | 2 | `parse_run.py` drops every dcgmi line and halves DEC % with 2 GPUs | confirmed on sample lines |
| C06.2 | 2 | `int8-calib-file` is in the wrong section | confirmed |
| C06.2 | 2 | `sync=0` runs faster than 30 fps, which breaks the capacity formula | check on VM |
| C06.2 | 4 | the drill needs DeepStream and Docker in the same place | confirmed |
| C07.1 | 2-4 | no `securityContext`: team-a (`restricted`) refuses the pod | confirmed |
| C07.1 | 3 | DP2 asks 8 CPU / 32Gi, quota 4 / 16Gi | confirmed |
| C02.1, C06.2, capstone | - | topics for a Kafka cluster named `course`, but no manifest creates that cluster | confirmed |
| C05.1 | 3 | the `bench` pod has no `securityContext`: team-a (`restricted`) refuses it | confirmed |
| C05.2 | 2 | Envoy route needs a `jwks` Service that is not in the repo | confirmed |
| C07.1 | 2, 4 | the manifest loads adapters that are only made in Step 4 | check on VM |
| C07.2 | - | C07.1's vLLM has no `--enable-auto-tool-choice`, the agent needs tool calls | check on VM |
| X2 | 3 | same `securityContext` problem; asks 24Gi, quota 16Gi | confirmed |

## Cannot run on 2 x RTX 4090

- C04.2: Terraform plan/apply on AWS. Use the offline plan.
- C01.2, C06.2, C09.1, C09.2: live DCGM profiling metrics (`SM_ACTIVE`). Check on VM.
