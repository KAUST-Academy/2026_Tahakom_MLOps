# Lab C01.2 on your own NVIDIA GPU

Same lab as the [README](README.md). Do [C01.1 on your own GPU](../C01.1-gpu-container-isolation/OWN_GPU.md) first: same PC,
Python environment and cluster.

Tested on 24 December 2026 on the PC described in the C01.1 guide.

| Step | Runs on |
|---|---|
| 1 utilization | your GPU; power draw stands in for `SM_ACTIVE` |
| 2 fault drill | the kind cluster, `--simulate-xid` (your card is not touched) |
| 3 data path | your disk |
| 4 showback | `fixtures/recorded_dcgm.csv` |

Prerequisites: NVIDIA driver **580.65 or newer** (`make venv` installs PyTorch for CUDA 13) and about 2 GB of free GPU memory.
Close games and other GPU programs.

```bash
source ~/2026_Tahakom_MLOps/Code/.venv/bin/activate
cd ~/2026_Tahakom_MLOps/Code/labs/C01.2-gpu-platform-evidence
python -c "import torch; print(torch.version.cuda, torch.cuda.is_available())"     # must end with True
```

## Step 1 - GPU_UTIL is not utilization

`SM_ACTIVE` comes from DCGM on data center GPUs. On your card, compare GPU_UTIL with power draw (about 2.5 min, loud fans):

```bash
python tools/own_gpu_util.py                                    # your GPU: utilization_own_gpu
python tools/util_report.py --csv fixtures/recorded_dcgm.csv    # the lab's L4 trace, for the evidence check
```

| Workload | GPU_UTIL | Power (RTX 3060 Ti, 220 W limit) |
|---|---|---|
| `matmul`: large matrix products | 100 % | 210 W |
| `onesm`: one long kernel on 32 values | 91-94 % | 78 W |
| `tiny`: one very short kernel on 1 value | 40 % | 76 W |

`matmul` and `onesm` look equally busy; only the power shows that `onesm` leaves most of the card idle. `tiny` reads about
100 % in the README but lower on WSL2, probably because the GPU waits between kernels; `onesm` was added for this reason.
Power is a hint, not a measurement of SM activity: clocks and memory traffic change it too.

## Step 2 - From Xid to quarantine

```bash
kubectl apply -f manifests/npd-gpu-xid.yaml
kubectl -n kube-system rollout status ds/node-problem-detector --timeout=180s
NODE=$(kubectl get nodes -l course.mlops/pool=gpu -o jsonpath='{.items[0].metadata.name}')
python tools/remediate.py --node $NODE --simulate-xid           # detected ... returned-to-service, 48 s
kubectl get nodes                                               # all Ready, no SchedulingDisabled
```

The fault and the reboot are simulated; the taint, cordon and drain are real. Skip the README's 2.2: it writes to the kernel
log, which every kind node shares.

## Step 3 - Data path and checkpoint stall

```bash
python tools/io_bench.py --dir ../../data/work/c012-bench --shards 8 --shard-mb 64 --ckpt-mb 512
python tools/stall_budget.py --params 66e6 --from-evidence --interval-min 10
python tools/stall_budget.py --params 7e9  --from-evidence --interval-min 30
```

| Test PC, checkpoint write 2317 MB/s | 66M parameters, every 10 min | 7B parameters, every 30 min |
|---|---|---|
| checkpoint size | 0.97 GB | 98 GB |
| stall, synchronous | 0.42 s (0.07 %) | 42 s (2.3 %) |
| stall, asynchronous | 0.10 s | 9.8 s |

The 7B line is arithmetic: a model of that size does not train on an 8 GB card. WSL2 writes to a virtual disk and Windows may
cache it, so treat these speeds as an upper limit for the disk itself.

## Step 4 - Showback

```bash
python tools/showback.py --csv fixtures/recorded_dcgm.csv       # team-a 46.7 %, team-b 0.0 %
```

## Evidence

```bash
make -C ../.. evidence-check LAB=C01.2                          # C01.2: evidence complete
```
