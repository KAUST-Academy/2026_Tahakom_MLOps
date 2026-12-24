# Lab C01.1 on your own NVIDIA GPU

Use this guide with the lab's [README](README.md) when you have an NVIDIA GeForce or RTX card in your own PC.
The README's GPU route expects an AWS cluster with an L4, and its CPU route never touches a real GPU.
Here Step 1 runs on your card.

**Status: work in progress.** Prerequisites and Steps 1.1, 1.3 and 1.4 are tested. Steps 1.2, 2, 3 and 4 are being
tested and will be added.

## Tested on

| Item | Value |
|---|---|
| GPU | NVIDIA GeForce RTX 3060 Ti, 8 GB |
| NVIDIA driver (Windows) | 581.80 (CUDA 13.0) |
| CPU, RAM | Intel Core i7-12700K, 32 GB |
| Windows | Windows 10 Pro, build 19045 |
| WSL2 | Ubuntu 24.04.3 LTS |
| Docker | Docker Desktop 4.49.0 (Engine 28.5.1), 16 GB memory, 20 CPUs |
| Date | 24 December 2026 |

## Prerequisites (Windows)

| You need | Why | How to get it |
|---|---|---|
| An NVIDIA card, RTX 20 series or newer (GTX 16 also) | the lab's GPU program is compiled for these generations | - |
| NVIDIA driver 570.26 or newer | the lab image uses CUDA 12.8 | update it in Windows, with the NVIDIA app |
| WSL2 with Ubuntu 24.04 | the lab's commands and scripts are written for Linux | `wsl --install -d Ubuntu-24.04` in PowerShell as administrator, then restart |
| Docker Desktop with Docker Engine 25 or newer, using WSL2 | builds and runs the containers | `winget install -e --id Docker.DockerDesktop` |
| 16 GB RAM or more, with 10 GB for Docker | the Kubernetes steps | - |
| 60 GB free disk (recommended) | the two Step 1 images show as 16.4 GB and 7.4 GB | - |
| `git`, `jq` in Ubuntu | get the course, read JSON | `sudo apt update && sudo apt install -y git jq` |

- Install the NVIDIA driver in **Windows only**. Do not install a Linux NVIDIA driver inside Ubuntu: WSL2 uses the Windows one.
- In Docker Desktop, open Settings > Resources > WSL integration and turn on your Ubuntu.
- No NVIDIA card, or a Mac: use the README's CPU route.

### Check your PC

In PowerShell:

```powershell
nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv
wsl -l -v
docker version
```

Then in the **Ubuntu** tab of Windows Terminal, where every command from here on runs:

```bash
docker run --rm --gpus all ubuntu nvidia-smi
```

Continue only when this last command shows your card.

### Get the course

Clone inside Ubuntu, not on `C:\`: a Windows copy changes the line endings, which breaks some of the lab's scripts.

```bash
cd ~
git clone -b online-labs-tested https://github.com/KAUST-Academy/2026_Tahakom_MLOps.git
```

## Step 1.1 - Build the two images

```bash
cd ~/2026_Tahakom_MLOps/Code/labs/C01.1-gpu-container-isolation/docker
mkdir -p ~/lab-results
docker build --target build   -t gpu-probe:build .
docker build --target runtime -t gpu-probe:runtime .
docker images | grep gpu-probe | tee ~/lab-results/images.txt
```

The first build downloads several GB. Result on the test PC:

| Image | Size shown by `docker images` | What is in it |
|---|---|---|
| `gpu-probe:build` | 16.4 GB | the full CUDA toolkit, needed only to compile |
| `gpu-probe:runtime` | 7.39 GB | only what the program needs to run; this is the one you ship |

## Step 1.3 - Run it on your GPU

The README uses `--device nvidia.com/gpu=0`, for a Linux machine set up with `nvidia-ctk`. On Docker Desktop use `--gpus all`:

```bash
docker run --rm --gpus all gpu-probe:runtime | tee ~/lab-results/probe.json
```

It took under a second on the test PC. Look for these values:

| In the output | Meaning |
|---|---|
| `"route": "gpu"` | the container found a real GPU |
| `"name": "NVIDIA GeForce RTX 3060 Ti"` | your card's name |
| `"driver_api": 13000`, `"runtime": 12080` | the driver supports CUDA 13.0, the image uses 12.8; the first must not be lower |
| `"ok": true`, `"errors": 0` | the program ran on the GPU and every result was correct |

## Step 1.4 - Does the driver match CUDA?

Predict each verdict before you run it:

```bash
DRIVER=$(nvidia-smi --query-gpu=driver_version --format=csv,noheader | head -1)
python3 ../tools/cuda_compat.py --driver "$DRIVER" --cuda 12.8 | tee ~/lab-results/compat.json
python3 ../tools/cuda_compat.py --driver "$DRIVER" --cuda 13.0
python3 ../tools/cuda_compat.py --driver 520.00 --cuda 12.8
```

| Test | Verdict on the test PC (driver 581.80) |
|---|---|
| your driver, CUDA 12.8 | `ok` |
| your driver, CUDA 13.0 | `ok`; it fails with a driver older than 580.65.06 |
| a pretend old driver 520.00, CUDA 12.8 | `fail` |

Now ask for a CUDA version no driver has:

```bash
docker run --rm --gpus all -e NVIDIA_REQUIRE_CUDA="cuda>=99.0" gpu-probe:runtime
echo "exit code: $?"
```

This must fail. The container is refused before it starts, with exit code 125 and:

```
nvidia-container-cli: requirement error: unsatisfied condition: cuda>=99.0, please update your driver to a newer version
```

## Troubleshooting

- **Ctrl+V does not paste in Ubuntu, or you see `^M: command not found`:** use Windows Terminal (type `wt` in PowerShell) and open its Ubuntu tab.
- **`docker` is not found in Ubuntu:** turn on WSL integration in Docker Desktop (see Prerequisites).
- **You forgot your Ubuntu password:** in PowerShell run `wsl -d Ubuntu -u root passwd YOUR_UBUNTU_USER`. Use the distro name that `wsl -l -v` shows.
- **The container is refused although you did not ask for CUDA 99:** your Windows NVIDIA driver is too old. Update it and try again.
