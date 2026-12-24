# Lab C01.1 on your own NVIDIA GPU

Same lab as the [README](README.md), on a Windows PC with a GeForce or RTX card. Read the README for the concepts and the
checkpoint questions; run the commands here.

| Step | Runs on |
|---|---|
| 1 and 4 | your GPU, through Docker |
| 2 and 3 | a kind cluster with fake GPUs: quota, Kueue, taints and network rules are real, but `kind` does not reach your card |

Tested on 24 December 2026: RTX 3060 Ti 8 GB, driver 581.80, i7-12700K, 32 GB RAM, Windows 10 Pro 19045, WSL2 Ubuntu 24.04.3,
Docker Desktop 4.49.0 (Engine 28.5.1). Not tested: other cards, native Linux.

## Prerequisites

| Need | Version | Install |
|---|---|---|
| NVIDIA card | RTX 20 series, GTX 16 series or newer | - |
| NVIDIA driver, in Windows only | **580.65 or newer** (this lab alone: 570.26) | NVIDIA app |
| WSL2 with Ubuntu | 24.04 | `wsl --install -d Ubuntu-24.04` (PowerShell as administrator), then restart |
| Docker Desktop | Engine 25 or newer | `winget install -e --id Docker.DockerDesktop`, then Settings > Resources > WSL integration: turn on Ubuntu |
| RAM, disk | 16 GB (10 GB for Docker), about 60 GB free | - |
| Ubuntu packages | - | `sudo apt update && sudo apt install -y git jq make python3-venv` |

Do not install an NVIDIA driver inside Ubuntu: WSL2 uses the Windows one. No NVIDIA card, or a Mac: use the README's CPU route.

Every command below runs in an Ubuntu tab of Windows Terminal:

```bash
docker run --rm --gpus all ubuntu nvidia-smi      # must show your card; check "Driver Version"
cd ~ && git clone -b online-labs-tested https://github.com/KAUST-Academy/2026_Tahakom_MLOps.git   # not under /mnt/c or C:\
```

## Step 1 - Build and validate the runtime

1.1 Build both stages. The first build downloads several GB.

```bash
cd ~/2026_Tahakom_MLOps/Code/labs/C01.1-gpu-container-isolation/docker
mkdir -p ~/lab-results
docker build --target build   -t gpu-probe:build .
docker build --target runtime -t gpu-probe:runtime .
docker images | grep gpu-probe | tee ~/lab-results/images.txt      # 16.4 GB and 7.39 GB on the test PC
```

1.3 Run it on your GPU. Docker Desktop uses `--gpus all` instead of the README's `--device nvidia.com/gpu=0`.

```bash
docker run --rm --gpus all gpu-probe:runtime | tee ~/lab-results/probe.json
#   -> "route": "gpu", your card's name, "ok": true; "driver_api" must not be lower than "runtime"
```

1.4 Driver/CUDA compatibility. Predict each verdict first.

```bash
DRIVER=$(nvidia-smi --query-gpu=driver_version --format=csv,noheader | head -1)
python3 ../tools/cuda_compat.py --driver "$DRIVER" --cuda 12.8 | tee ~/lab-results/compat.json   # ok
python3 ../tools/cuda_compat.py --driver "$DRIVER" --cuda 13.0      # ok from driver 580.65.06, fail below it
python3 ../tools/cuda_compat.py --driver 520.00 --cuda 12.8         # a pretend old driver: fail
docker run --rm --gpus all -e NVIDIA_REQUIRE_CUDA="cuda>=99.0" gpu-probe:runtime ; echo "exit=$?"
#   -> "requirement error: unsatisfied condition: cuda>=99.0", exit=125
```

## Cluster setup (about 10 min, once for all labs)

Tools:

```bash
mkdir -p ~/.local/bin && cd ~/.local/bin
curl -fLo kind https://github.com/kubernetes-sigs/kind/releases/download/v0.30.0/kind-linux-amd64
curl -fLo kubectl https://dl.k8s.io/release/v1.34.0/bin/linux/amd64/kubectl
curl -fLo yq https://github.com/mikefarah/yq/releases/download/v4.47.1/yq_linux_amd64
curl -fL https://get.helm.sh/helm-v3.19.0-linux-amd64.tar.gz | tar xz --strip-components=1 linux-amd64/helm
chmod +x kind kubectl yq helm
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc
export PATH="$HOME/.local/bin:$PATH"
```

Python environment, cluster, registry, fake GPUs and Kueue:

```bash
cd ~/2026_Tahakom_MLOps/Code
make venv PY=/usr/bin/python3                                  # about 6 min
make fixtures
kind create cluster --config platform/kind/cluster.yaml        # about 1 min
platform/kind/local-registry.sh
platform/kind/fake-gpus.sh
kubectl wait --for=condition=Ready node --all --timeout=120s
curl -s localhost:5001/v2/; echo                               # {}
platform/bootstrap.sh --only kueue
```

1.2 Push and pin by digest. The cluster uses the small CPU image: on a fake GPU the 7.39 GB one prints the same result.

```bash
cd ~/2026_Tahakom_MLOps/Code/labs/C01.1-gpu-container-isolation/docker
docker build -f Dockerfile.cpu -t gpu-probe:cpu .
export REGISTRY=localhost:5001
export REG="$REGISTRY/team-a"
docker tag gpu-probe:cpu $REG/gpu-probe:c011 && docker push $REG/gpu-probe:c011
export IMG=$(docker buildx imagetools inspect $REG/gpu-probe:c011 --format '{{json .Manifest}}' | jq -r '"'$REG'/gpu-probe@" + .digest')
echo "$IMG"                                                    # must contain @sha256:
echo "export REGISTRY=localhost:5001 REG=$REG IMG=$IMG" > ~/lab-results/env.sh
```

Run these first in every new tab:

```bash
source ~/2026_Tahakom_MLOps/Code/.venv/bin/activate
source ~/lab-results/env.sh
cd ~/2026_Tahakom_MLOps/Code/labs/C01.1-gpu-container-isolation
```

## Step 2 - Isolate two tenants

2.1 Apply the tenancy model. The `v1beta1 is deprecated` warning is harmless.

```bash
kubectl apply -f manifests/00-namespaces.yaml -f manifests/10-quota.yaml \
              -f manifests/20-kueue.yaml -f manifests/30-priority.yaml -f manifests/40-networkpolicy.yaml
kubectl get clusterqueues,localqueues -A
```

2.2 Run the admitted workload.

```bash
scripts/render.sh $IMG | yq 'select(.metadata.name == "gpu-probe")' | kubectl apply -f -
until kubectl -n team-a get pod -l job-name=gpu-probe -o name | grep -q .; do sleep 2; done
kubectl -n team-a wait --for=condition=Ready pod -l job-name=gpu-probe --timeout=120s
kubectl -n team-a get workloads                                # ADMITTED True
MLOPS_ROUTE=gpu python scripts/record_evidence.py runtime --probe-log ~/lab-results/probe.json --compat ~/lab-results/compat.json
python scripts/record_evidence.py placement --job gpu-probe --namespace team-a
```

`MLOPS_ROUTE=gpu` marks Step 1 as a real GPU run; without it the record says `cpu`.

2.3 Borrowing. Each Job lasts 2 minutes: run the whole block at once.

```bash
probe() { scripts/render.sh $IMG | yq "select(.metadata.name == \"gpu-probe\") | .metadata.name = \"$1\" | .metadata.namespace = \"$2\"" | kubectl apply -f -; }
kubectl -n team-a delete job gpu-probe gpu-probe-2 --ignore-not-found
probe gpu-probe team-a
probe gpu-probe-2 team-a
sleep 15; kubectl get workloads -A                             # both True: team-a borrows team-b's GPU
probe gpu-probe-b team-b
sleep 15; kubectl get workloads -A                             # gpu-probe-b True, gpu-probe-2 False
kubectl get events -n team-a --field-selector reason=Preempted # "due to reclamation within the cohort"
```

2.4 Prove the refusals (about 1 min). D1, D2, D3 and D5 are denied; D4 is accepted, as the README explains.

```bash
scripts/denial_tests.sh $IMG
python scripts/record_evidence.py denials --results denials.json
```

## Step 3 - Restart behavior

Run the whole block at once.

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
kubectl -n team-a get $POD                                     # RESTARTS 1
kubectl -n team-a logs $POD | tail -1 > ~/lab-results/after.json
jq -c '{pod, started_at, restart_marker}' ~/lab-results/before.json ~/lab-results/after.json   # same pod; false, then true
python scripts/record_evidence.py restart --before ~/lab-results/before.json --after ~/lab-results/after.json
```

## Step 4 - Share one GPU

The README's time slicing needs the GPU Operator on a GPU node. Docker shows the same effect on your card:

```bash
for i in 1 2 3 4; do docker run --rm --gpus all -e PROBE_SLEEP=15 gpu-probe:runtime > ~/lab-results/shared-$i.json & done; wait
jq -r '.gpus[0].uuid' ~/lab-results/shared-*.json | sort | uniq -c                               # 4 x same UUID
jq -c '{started_at, memory: .gpus[0].memory, ok: .kernel.ok}' ~/lab-results/shared-*.json        # each sees the full memory
```

Nothing divides the memory between the four. GeForce cards have no MIG, so they cannot be split safely.

## Evidence

```bash
python scripts/record_evidence.py manifests --dir manifests
make -C ../.. evidence-check LAB=C01.1                         # C01.1: evidence complete
```

Keep the cluster for the next labs. `docker rmi gpu-probe:build` frees the largest image. At the end of the course:
`kind delete cluster --name mlops && docker rm -f kind-registry`.

## Troubleshooting

- Container refused, or torch does not see the GPU: the Windows driver is older than the version above. Update it.
- Ctrl+V does not paste in Ubuntu (`^M: command not found`): use Windows Terminal (`wt`), Ubuntu tab.
- `docker` not found in Ubuntu: turn on WSL integration in Docker Desktop.
- `scripts/render.sh: No such file` or `probe: command not found`: wrong folder or a new tab. Run the three "every new tab" lines, then the whole block.
- The `until` line never ends: Ctrl+C, then `kubectl -n team-a get workloads` shows why the Job was not admitted.
- `make venv` retries `pypi.ngc.nvidia.com`: an old pip setting. Ctrl+C, `export PIP_CONFIG_FILE=/dev/null`, run it again.
- Forgotten Ubuntu password: in PowerShell, `wsl -d Ubuntu -u root passwd YOUR_USER` (distro name from `wsl -l -v`).
