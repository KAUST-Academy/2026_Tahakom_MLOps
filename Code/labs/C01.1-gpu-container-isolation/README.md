# Lab C01.1 - GPU Container Isolation

**Day 1 - AI Infrastructure and GPU Platforms - 120 min + 30 min capstone thread**

You build a pinned GPU image, prove what the runtime injected, then make two
tenants share one GPU pool safely: quota, Kueue admission, taints, network
boundaries, a denied request of each kind, and a restart you can explain.

| Route | You need | What changes |
|---|---|---|
| GPU | Team sandbox (`platform/terraform/sandbox`), one L4 node, Docker 25+, NVIDIA Container Toolkit 1.17+ on a build VM | Everything runs for real |
| CPU | kind cluster with fake GPUs (`platform/kind`), Docker | Steps 1.3 and 4 are read-and-explain; the probe reports `route: cpu`; quota, Kueue, taints and network steps are identical |

**Your own NVIDIA GPU (GeForce or RTX, on Windows with WSL2):** follow [OWN_GPU.md](OWN_GPU.md) instead of the two routes above.

Prerequisites: `make venv fixtures`, a working `kubectl` context, `platform/bootstrap.sh --only kueue` done by the instructor
(GPU route: also `gpu-operator`, for Step 4).
CPU route: besides the kind cluster, you need the course-wide local registry (one container,
`localhost:5001`, used by every lab that pushes an image). If `curl -s localhost:5001/v2/` prints
nothing, start it once from the repo root: `platform/kind/local-registry.sh`. Then
`export REGISTRY=localhost:5001` in every shell you use for the labs.

## GPU route: requirements and run times

| Need | Value |
|---|---|
| GPU | 1, under 1 GB of memory used; a second one to run both probes of Step 2.3 at once |
| Driver | 570.26 or newer (the image has CUDA 12.8) |
| Disk | about 15 GB for the two images (10.4 GB build stage, 4.5 GB runtime) |

Tested on 31 December 2026: 2 x RTX 4090 (48 GB each), driver 580.95.05 (CUDA 13.0), 46 vCPU, 98 GB RAM,
Ubuntu 22.04, a kind cluster with the real GPUs (nvkind). Command time only, without reading:

| Step | Time |
|---|---|
| 1.1 build | 2 min the first time, 10 s cached |
| 1.2 push | 5 min the first time |
| 1.3-1.4 | a few seconds |
| 2.1-2.2 | 10-35 s |
| 2.3 borrow and reclaim | 45 s |
| 2.4 refusals | 40 s |
| 3 restart | 30 s |
| 4 time slicing | 30 s |

## Step 1 - Build and validate the runtime (35 min)

1.1 Build both stages and compare them. The devel stage carries nvcc and headers; only the runtime stage ships.

```bash
cd labs/C01.1-gpu-container-isolation/docker
docker build --target build   -t gpu-probe:build .
docker build --target runtime -t gpu-probe:runtime .
docker images | grep gpu-probe          # record both sizes
# CPU route: docker build -f Dockerfile.cpu -t gpu-probe:runtime .
```

1.2 Push and pin by digest. Every later step uses the digest, never the tag.

```bash
export REG="$REGISTRY/team-a"     # GPU route: REGISTRY from the sandbox outputs; CPU route: localhost:5001
docker tag gpu-probe:runtime $REG/gpu-probe:c011 && docker push $REG/gpu-probe:c011
export IMG=$(docker buildx imagetools inspect $REG/gpu-probe:c011 --format '{{json .Manifest}}' | jq -r '"'$REG'/gpu-probe@" + .digest')
echo $IMG
```

1.3 GPU route: see what CDI injects. (CPU route: skip the `--device` flag, there is nothing to inject.)

```bash
sudo nvidia-ctk cdi generate --output=/etc/cdi/nvidia.yaml
nvidia-ctk cdi list                                   # nvidia.com/gpu=0, =all, =GPU-<uuid>
docker run --rm --device nvidia.com/gpu=0 $IMG | tee probe.json
# CPU route, same file for Step 1.4:  docker run --rm $IMG | tee probe.json
grep -E 'hostPath|containerPath' /etc/cdi/nvidia.yaml | head -20   # device nodes and libs mounted
```

1.4 Driver/CUDA compatibility, including one controlled failure.

```bash
DRIVER=$(nvidia-smi --query-gpu=driver_version --format=csv,noheader | head -1)   # CPU route: use 570.124.06
python ../tools/cuda_compat.py --driver $DRIVER --cuda 12.8 | tee compat.json
python ../tools/cuda_compat.py --driver $DRIVER --cuda 13.0      # predict before you run it
# GPU route only: the toolkit enforces NVIDIA_REQUIRE_CUDA with --gpus; the CDI --device of 1.3 skips the check.
docker run --rm --runtime=runc --gpus all -e NVIDIA_REQUIRE_CUDA="cuda>=99.0" $IMG
#   -> "requirement error: unsatisfied condition: cuda>=99.0, please update your driver to a newer version"
```

Record the image sizes, the injected devices and the error text (on the CPU route
`probe.json` comes from the `docker run --rm $IMG` line in 1.3). Then:

```bash
python ../scripts/record_evidence.py runtime --probe-log probe.json --compat compat.json
```

Checkpoint: why does the runtime image still run when the host driver is
older than the image's CUDA minor version, but not older than its major floor?

## Step 2 - Isolate two tenants (45 min)

2.1 Apply the tenancy model and read each file before you apply it.

```bash
cd ..
kubectl apply -f manifests/00-namespaces.yaml -f manifests/10-quota.yaml \
              -f manifests/20-kueue.yaml -f manifests/30-priority.yaml -f manifests/40-networkpolicy.yaml
kubectl get clusterqueues,localqueues -A
```

2.2 Run the admitted workload.

```bash
scripts/render.sh $IMG | yq 'select(.metadata.name == "gpu-probe")' | kubectl apply -f -
kubectl -n team-a get workloads -w           # Admitted=True, then the Job unsuspends; Ctrl-C when it is
kubectl -n team-a logs job/gpu-probe | tail -1 > before.json
python scripts/record_evidence.py placement --job gpu-probe --namespace team-a
```

2.3 Borrowing: while team-a's probe runs, submit a second probe in team-a
(`scripts/render.sh $IMG | yq 'select(.metadata.name == "gpu-probe") | .metadata.name = "gpu-probe-2"' | kubectl apply -f -`).
It is admitted by borrowing team-b's idle GPU; on a node with one GPU its pod stays Pending (the namespace quota is 2 for exactly this reason:
Kueue's nominal quota plus its borrowing limit; the two must agree). Now submit one in team-b and
watch Kueue reclaim (preempt) the borrowed quota
(`scripts/render.sh $IMG | yq 'select(.metadata.name == "gpu-probe") | .metadata.name = "gpu-probe-b" | .metadata.namespace = "team-b"' | kubectl apply -f -`).
Record the events:
`kubectl get events -n team-a --field-selector reason=Preempted`.

2.4 Prove the refusals. Each one must fail, and you must say which layer refused it.

```bash
scripts/denial_tests.sh $IMG                 # writes denials.json
python scripts/record_evidence.py denials --results denials.json   # exits 1 if D1-D3 or D5 were not refused
```

| Test | Expected refusal | Layer |
|---|---|---|
| D1 three GPUs in team-a (quota 2) | `exceeded quota: gpu-quota` | API server, ResourceQuota |
| D2 no toleration | Pending, `untolerated taint {nvidia.com/gpu}` | Scheduler |
| D3 wrong LocalQueue | Job stays suspended, workload inadmissible | Kueue admission |
| D4 `limits.nvidia.com/gpu` quota | accepted but never enforced (extended resources are quota'd on `requests` only); recorded as `expect_refusal: false` | none: not a safeguard |
| D5 team-b calls team-a | timeout, team-a to team-a returns 200 | NetworkPolicy |

## Step 3 - Restart behavior (20 min)

```bash
# The probe pod sleeps PROBE_SLEEP=120 s then completes; Steps 2.3-2.4 take longer. If the pod is
# Completed, start a fresh one first:
#   kubectl -n team-a delete job gpu-probe && scripts/render.sh $IMG | yq 'select(.metadata.name == "gpu-probe")' | kubectl apply -f -
#   until kubectl -n team-a get pod -l job-name=gpu-probe -o name | grep -q .; do sleep 2; done   # Kueue admits it first
#   kubectl -n team-a wait --for=condition=Ready pod -l job-name=gpu-probe --timeout=120s
POD=$(kubectl -n team-a get pod -l job-name=gpu-probe -o name | head -1)
kubectl -n team-a get $POD -o jsonpath='{.status.phase}{"\n"}'          # must be Running
kubectl -n team-a logs $POD | tail -1 > before.json                      # re-take it from this pod
kubectl -n team-a exec $POD -- sh -c 'kill 1'   # the image has no `kill` binary, the shell builtin works
kubectl -n team-a get $POD -w                 # RESTARTS 1; Ctrl-C
kubectl -n team-a logs $POD | tail -1 > after.json
python scripts/record_evidence.py restart --before before.json --after after.json
```

Explain: the container restarted in the same pod, so the device allocation
held, and `restart_marker` is true because the `/scratch` emptyDir outlived the
container. Now delete the pod instead. Is the GPU UUID guaranteed to be the same?
What would a checkpointing training job need from you here?

## Step 4 - Time slicing (GPU route, 15 min)

```bash
NODE=$(kubectl get nodes -l course.mlops/pool=gpu -o name | head -1)
kubectl get $NODE -o jsonpath='{.status.allocatable.nvidia\.com/gpu}'; echo      # 1 per GPU
kubectl label $NODE nvidia.com/device-plugin.config=time-sliced-4 --overwrite
sleep 60; kubectl get $NODE -o jsonpath='{.status.allocatable.nvidia\.com/gpu}'; echo  # 4 per GPU
scripts/render.sh $IMG | yq 'select(.metadata.name == "shared-probe")' | kubectl apply -f -   # 4 pods, 2 at a time (team-a's limit)
kubectl -n team-a wait --for=condition=Complete job/shared-probe --timeout=180s
kubectl -n team-a logs -l job-name=shared-probe | jq -r '.gpus[0].uuid' | sort | uniq -c   # 4 pods, one UUID per physical GPU
kubectl label $NODE nvidia.com/device-plugin.config=exclusive --overwrite
```

The node counts four GPUs per card, and the quota and Kueue count two in use, but no card was added. What isolation did the tenants lose?
(Memory, fault and performance isolation. MIG would keep them; time slicing does not.)

## Evidence

```bash
python scripts/record_evidence.py manifests --dir manifests
make -C ../.. evidence-check LAB=C01.1
```

Records: `runtime`, `placement`, `denials`, `restart`, `manifests` in `evidence/C01.1/`.

## Capstone thread (30 min, M1)

Copy `manifests/10-quota.yaml`, `20-kueue.yaml` and `30-priority.yaml` into
your team repository under `deploy/platform/`, rename the namespace to your
team, and commit. Argo CD will own them from Day 4.

## Troubleshooting

- `scripts/denial_tests.sh` stops with "could not split": run it from a shell where `awk` and `mktemp` work (macOS and Linux both do) and pass the digest reference, not a tag.
- `before.json` is empty: the pod has not printed yet, or is not the probe image you just built (rebuild and push after a `git pull`).
- Job never starts: missing `kueue.x-k8s.io/queue-name` label, or LocalQueue in another namespace.
- Pod rejected by Pod Security: the namespaces enforce `restricted`; keep the securityContext blocks.
- D5 returns 200 cross-tenant: the CNI does not enforce NetworkPolicy (EKS: vpc-cni `enableNetworkPolicy`; kind 0.24+ enforces it).
- `NVIDIA_REQUIRE_CUDA` is ignored and the container starts: Docker used CDI (`--device`, or `nvidia` as the default runtime). Use the Step 1.4 line with `--runtime=runc --gpus all`.
- `allocatable` does not change after relabeling: the device plugin pod restarts per node; check `kubectl -n gpu-operator logs ds/nvidia-device-plugin-daemonset`.
