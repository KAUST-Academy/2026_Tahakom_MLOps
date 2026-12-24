# Lab C01.1 on your own NVIDIA GPU

Use this guide with the lab's [README](README.md) when you have an NVIDIA GeForce or RTX card in your own PC.
The README's GPU route expects an AWS cluster with an L4, and its CPU route never touches a real GPU.
Here Step 1 runs on your card, and Steps 2 and 3 run in a small cluster on your PC.

**Status: every step below was run on the test PC and the evidence check passes.** Other cards and Linux without Windows
are not tested yet.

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
| NVIDIA driver 580.65 or newer (this lab alone: 570.26) | this lab's image uses CUDA 12.8; the next labs use PyTorch for CUDA 13 | update it in Windows, with the NVIDIA app |
| WSL2 with Ubuntu 24.04 | the lab's commands and scripts are written for Linux | `wsl --install -d Ubuntu-24.04` in PowerShell as administrator, then restart |
| Docker Desktop with Docker Engine 25 or newer, using WSL2 | builds and runs the containers | `winget install -e --id Docker.DockerDesktop` |
| 16 GB RAM or more, with 10 GB for Docker | the Kubernetes steps | - |
| 60 GB free disk (recommended) | the two Step 1 images show as 16.4 GB and 7.4 GB | - |
| `git`, `jq`, `make`, `python3-venv` in Ubuntu | get the course, read JSON, save evidence | `sudo apt update && sudo apt install -y git jq make python3-venv` |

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

## Set up the cluster

The README's Step 1.2 needs a registry, and the registry script needs a running cluster, so create the cluster first.

**The cluster's GPUs are pretend.** `kind` does not pass your card through, so Steps 2 and 3 teach the sharing rules, which
are real, without touching your GPU. Your card did its part in Step 1.

### Tools

```bash
mkdir -p ~/.local/bin && cd ~/.local/bin
curl -fLo kind https://github.com/kubernetes-sigs/kind/releases/download/v0.30.0/kind-linux-amd64
curl -fLo kubectl https://dl.k8s.io/release/v1.34.0/bin/linux/amd64/kubectl
curl -fLo yq https://github.com/mikefarah/yq/releases/download/v4.47.1/yq_linux_amd64
curl -fL https://get.helm.sh/helm-v3.19.0-linux-amd64.tar.gz | tar xz --strip-components=1 linux-amd64/helm
chmod +x kind kubectl yq helm
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc
export PATH="$HOME/.local/bin:$PATH"
kind version; kubectl version --client; helm version --short; yq --version; jq --version
```

### Python environment (about 6 minutes)

The scripts that save your evidence need it:

```bash
cd ~/2026_Tahakom_MLOps/Code
make venv PY=/usr/bin/python3
make fixtures
```

### Cluster, registry, pretend GPUs and Kueue (about 90 seconds)

```bash
cd ~/2026_Tahakom_MLOps/Code
kind create cluster --config platform/kind/cluster.yaml
platform/kind/local-registry.sh
platform/kind/fake-gpus.sh
kubectl wait --for=condition=Ready node --all --timeout=120s
curl -s localhost:5001/v2/; echo
platform/bootstrap.sh --only kueue
```

Expect three `Ready` nodes, `{}` from the registry, `mlops-worker2 now advertises 4 fake nvidia.com/gpu`, and `done` from
Kueue. A node that is `NotReady` in its first seconds is normal.

## Step 1.2 - Push the image and pin it

Use the small CPU probe image in the cluster. The 7.39 GB GPU image would only print the same `"route": "cpu"` there.

```bash
cd ~/2026_Tahakom_MLOps/Code/labs/C01.1-gpu-container-isolation/docker
docker build -f Dockerfile.cpu -t gpu-probe:cpu .
export REGISTRY=localhost:5001
export REG="$REGISTRY/team-a"
docker tag gpu-probe:cpu $REG/gpu-probe:c011 && docker push $REG/gpu-probe:c011
export IMG=$(docker buildx imagetools inspect $REG/gpu-probe:c011 --format '{{json .Manifest}}' | jq -r '"'$REG'/gpu-probe@" + .digest')
echo "$IMG"
echo "export REGISTRY=localhost:5001 REG=$REG IMG=$IMG" > ~/lab-results/env.sh
```

`$IMG` must end in `@sha256:` and a long code. That digest identifies the exact image; a tag such as `:c011` can be moved.

**Run these three lines first in every new Ubuntu tab.** Variables set in one tab do not exist in another:

```bash
source ~/2026_Tahakom_MLOps/Code/.venv/bin/activate
source ~/lab-results/env.sh
cd ~/2026_Tahakom_MLOps/Code/labs/C01.1-gpu-container-isolation
```

## Step 2 - Two teams share the GPUs

### 2.1 Set up the teams

```bash
kubectl apply -f manifests/00-namespaces.yaml -f manifests/10-quota.yaml \
              -f manifests/20-kueue.yaml -f manifests/30-priority.yaml -f manifests/40-networkpolicy.yaml
kubectl get clusterqueues,localqueues -A
```

A warning that `v1beta1` is deprecated is harmless.

### 2.2 Run the first job

```bash
scripts/render.sh $IMG | yq 'select(.metadata.name == "gpu-probe")' | kubectl apply -f -
until kubectl -n team-a get pod -l job-name=gpu-probe -o name | grep -q .; do sleep 2; done
kubectl -n team-a wait --for=condition=Ready pod -l job-name=gpu-probe --timeout=120s
kubectl -n team-a get workloads
kubectl -n team-a get pods -o wide
```

Expect `ADMITTED` to be `True` and the pod on `mlops-worker2`. Save the evidence. `MLOPS_ROUTE=gpu` marks the first record as
a real GPU run; without it the record says `cpu`:

```bash
MLOPS_ROUTE=gpu python scripts/record_evidence.py runtime --probe-log ~/lab-results/probe.json --compat ~/lab-results/compat.json
python scripts/record_evidence.py placement --job gpu-probe --namespace team-a
```

### 2.3 Borrow a GPU, then take it back

Each team owns 1 GPU and may borrow 1. Each job lasts only 2 minutes, so run this as one block in one tab:

```bash
probe() { scripts/render.sh $IMG | yq "select(.metadata.name == \"gpu-probe\") | .metadata.name = \"$1\" | .metadata.namespace = \"$2\"" | kubectl apply -f -; }
kubectl -n team-a delete job gpu-probe gpu-probe-2 --ignore-not-found
probe gpu-probe team-a
probe gpu-probe-2 team-a
sleep 15
echo "=== BEFORE: team A uses 2 GPUs"
kubectl get workloads -A

probe gpu-probe-b team-b
sleep 15
echo "=== AFTER: team B wants its GPU back"
kubectl get workloads -A
kubectl get events -n team-a --field-selector reason=Preempted | tee ~/lab-results/preempted.txt
```

| Job | Before | After |
|---|---|---|
| `gpu-probe` (team A) | admitted | admitted |
| `gpu-probe-2` (team A, on the borrowed GPU) | admitted | `False`: stopped, back in the queue |
| `gpu-probe-b` (team B) | - | admitted |

The event says `due to reclamation within the cohort`: team B took back its own GPU.

### 2.4 Requests that must be refused (about 1 minute)

```bash
scripts/denial_tests.sh $IMG
python scripts/record_evidence.py denials --results denials.json
```

| Test | Result on the test PC | Refused by |
|---|---|---|
| D1 three GPUs, limit two | `exceeded quota: gpu-quota` | ResourceQuota |
| D2 no toleration | `Pending`, `untolerated taint {nvidia.com/gpu: present}` | scheduler |
| D3 wrong queue | `LocalQueue team-a-gpu doesn't exist` | Kueue |
| D4 quota on `limits` | accepted, never enforced (`"denied": false` is correct) | nobody: it is not a safeguard |
| D5 team B calls team A | same team `200`, other team `000` (no answer) | NetworkPolicy |

## Step 3 - Crash a container and watch it restart

The job lasts 2 minutes, so run this as one block:

```bash
kubectl -n team-a delete job gpu-probe gpu-probe-2 --ignore-not-found
kubectl -n team-b delete job gpu-probe-b --ignore-not-found
sleep 5
scripts/render.sh $IMG | yq 'select(.metadata.name == "gpu-probe")' | kubectl apply -f -
until kubectl -n team-a get pod -l job-name=gpu-probe -o name | grep -q .; do sleep 2; done
kubectl -n team-a wait --for=condition=Ready pod -l job-name=gpu-probe --timeout=120s
POD=$(kubectl -n team-a get pod -l job-name=gpu-probe -o name | head -1)
sleep 3
kubectl -n team-a logs $POD | tail -1 > ~/lab-results/before.json
kubectl -n team-a exec $POD -- sh -c 'kill 1'
sleep 15
kubectl -n team-a get $POD
kubectl -n team-a logs $POD | tail -1 > ~/lab-results/after.json
jq -c '{pod, started_at, restart_marker}' ~/lab-results/before.json ~/lab-results/after.json
```

Expect `RESTARTS` 1, the same pod name twice, a later `started_at`, and `restart_marker` going from `false` to `true`: the
container restarted inside the same pod, and the pod's temporary folder survived.

## Save the evidence

```bash
python scripts/record_evidence.py restart --before ~/lab-results/before.json --after ~/lab-results/after.json
python scripts/record_evidence.py manifests --dir manifests
make -C ../.. evidence-check LAB=C01.1
```

It must end with `C01.1: evidence complete`.

## Step 4 - Share one GPU between four programs

The README's Step 4 uses NVIDIA's GPU Operator, which the course sets up only on AWS. Docker shows the same lesson on your
own card. This starts four containers on it at the same moment:

```bash
for i in 1 2 3 4; do docker run --rm --gpus all -e PROBE_SLEEP=15 gpu-probe:runtime > ~/lab-results/shared-$i.json & done; wait
jq -r '.gpus[0].uuid' ~/lab-results/shared-*.json | sort | uniq -c
jq -c '{started_at, memory: .gpus[0].memory, ok: .kernel.ok}' ~/lab-results/shared-*.json
```

| What you see | Meaning |
|---|---|
| one GPU UUID with a `4` in front | all four used the same card |
| the same `started_at`, and `"ok": true` four times | they shared it at the same time, and all worked |
| `"memory": "8192 MiB"` four times | each one sees the **whole** card: nothing divides the memory |

What isolation is lost? Memory, faults and performance: one program that takes too much memory can make the other three
fail. MIG gives each program its own slice, but only data center cards such as the A100 have it, not GeForce cards.

In Kubernetes this kind of sharing is called time slicing: one card is advertised as four. Read
`manifests/70-time-slicing.yaml` and the README's Step 4 to see how.

## Clean up

Keep the cluster for the next labs. To free disk space now, remove the largest image; it can be rebuilt with Step 1.1:

```bash
docker rmi gpu-probe:build
```

When you no longer need the cluster:

```bash
kind delete cluster --name mlops
docker rm -f kind-registry
```

## Troubleshooting

- **Ctrl+V does not paste in Ubuntu, or you see `^M: command not found`:** use Windows Terminal (type `wt` in PowerShell) and open its Ubuntu tab.
- **`docker` is not found in Ubuntu:** turn on WSL integration in Docker Desktop (see Prerequisites).
- **You forgot your Ubuntu password:** in PowerShell run `wsl -d Ubuntu -u root passwd YOUR_UBUNTU_USER`. Use the distro name that `wsl -l -v` shows.
- **The container is refused although you did not ask for CUDA 99:** your Windows NVIDIA driver is too old. Update it and try again.
- **`make venv` is very slow and warns about `pypi.ngc.nvidia.com`:** an old pip setting on your PC. Press Ctrl+C, run `export PIP_CONFIG_FILE=/dev/null` in the same tab, and start `make venv` again.
- **`scripts/render.sh: No such file or directory`, or `probe: command not found`:** you are in another folder or tab. Run the three lines at the end of Step 1.2, then the whole block again.
- **The `until` line never ends:** the job was not created or not admitted. Press Ctrl+C and run `kubectl -n team-a get workloads`.
