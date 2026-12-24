# Lab C01.2 on your own NVIDIA GPU

Use this guide with the lab's [README](README.md). Do [C01.1 on your own GPU](../C01.1-gpu-container-isolation/OWN_GPU.md)
first: this lab uses the same PC setup, Python environment and cluster.

**Status: work in progress.** Step 1 is tested. Steps 2, 3 and 4 are being tested and will be added.

| Step | On your own PC |
|---|---|
| 1 Is a busy GPU really busy? | on your real GPU; power draw stands in for one data center metric |
| 2 A GPU breaks | a pretend fault on the cluster, safe for your card |
| 3 Disk speed and checkpoint time | measured on your disk |
| 4 Which team wastes GPUs | the lab's recorded data |

Tested on 24 December 2026 with an NVIDIA GeForce RTX 3060 Ti (8 GB, 220 W), driver 581.80, Windows 10 Pro, WSL2 Ubuntu
24.04.3. The rest of the PC is listed in the C01.1 guide.

## Prerequisites

- NVIDIA driver **580.65 or newer**, newer than C01.1 needs: `make venv` installs a PyTorch built for CUDA 13.
- About 2 GB of free GPU memory. Close games and other programs that use the GPU: they change the numbers.

In every new Ubuntu tab:

```bash
source ~/2026_Tahakom_MLOps/Code/.venv/bin/activate
source ~/lab-results/env.sh
cd ~/2026_Tahakom_MLOps/Code/labs/C01.2-gpu-platform-evidence
python -c "import torch; print(torch.__version__, torch.version.cuda, torch.cuda.is_available())"
```

The last line must end with `True`. If it ends with `False`, update the NVIDIA driver in Windows.

## Step 1 - "Busy" does not mean "working hard"

"GPU busy %" (`GPU_UTIL`) only says that *some* program was running on the GPU, not how much of the card it used. The README
shows this with `SM_ACTIVE`, a DCGM metric for data center GPUs. On your card, compare the busy % with the power draw instead.

This runs three programs for 40 seconds each. The first uses the card's full power, so the fans get loud:

```bash
python tools/own_gpu_util.py
python tools/util_report.py --csv fixtures/recorded_dcgm.csv
```

| Program | What it does | Busy % | Power |
|---|---|---|---|
| `matmul` | multiplies huge matrices | 100 | 210 W |
| `tiny` | adds 1 to a single number, again and again | 40 | 76 W |
| `onesm` | a longer calculation on only 32 numbers | 94 | 78 W |

(Averages of 10 samples on the test PC. The card drew 16 W when idle.)

**Compare `matmul` with `onesm`.** Both look busy, but `onesm` draws about a third of the power, because it uses only a very
small part of the card. If you looked only at the busy %, you would think both programs use the GPU well.

`tiny` is the README's example, and there it also shows about 100 %. On this PC it showed about 40 %: each task is so short
that the GPU probably waits for the next one. That is why this guide adds `onesm`.

The second command runs the README's comparison on the lab's recorded L4 data, with the real `SM_ACTIVE` numbers. The lab's
evidence check needs that record. Your own result is saved next to it, as `utilization_own_gpu`.

Power is a rough sign, not a measurement of how much of the GPU works: clock speed and memory traffic change it too.
