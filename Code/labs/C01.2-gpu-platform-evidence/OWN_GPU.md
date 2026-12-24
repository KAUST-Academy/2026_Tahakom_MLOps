# Lab C01.2 on your own NVIDIA GPU

Same lab as the [README](README.md). Do [C01.1 on your own GPU](../C01.1-gpu-container-isolation/OWN_GPU.md) first: same PC,
Python environment and cluster.

**Work in progress:** Step 1 is ready. Steps 2 to 4 are being tested.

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
| `onesm`: one long kernel on 32 values | 94 % | 78 W |
| `tiny`: one very short kernel on 1 value | 40 % | 76 W |

`matmul` and `onesm` look equally busy; only the power shows that `onesm` leaves most of the card idle. `tiny` reads about
100 % in the README but lower on WSL2, probably because the GPU waits between kernels; `onesm` was added for this reason.
Power is a hint, not a measurement of SM activity: clocks and memory traffic change it too.
