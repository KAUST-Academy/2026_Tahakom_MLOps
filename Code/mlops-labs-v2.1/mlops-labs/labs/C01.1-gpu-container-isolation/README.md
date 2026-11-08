# Lab C01.1 - GPU Container Isolation

**Day 1 - AI Infrastructure and GPU Platforms - 120 min + 30 min capstone thread**

You build a pinned GPU image, prove what the runtime injected, then make two
tenants share one GPU pool safely: quota, Kueue admission, taints, network
boundaries, a denied request of each kind, and a restart you can explain.

| Route | You need | What changes |
|---|---|---|
| GPU | Team sandbox (`platform/terraform/sandbox`), one L4 node, Docker 25+, NVIDIA Container Toolkit 1.17+ on a build VM | Everything runs for real |
| CPU | kind cluster with fake GPUs (`platform/kind`), Docker | Steps 1.3 and 4 are read-and-explain; the probe reports `route: cpu`; quota, Kueue, taints and network steps are identical |

Prerequisites: `make venv fixtures`, a working `kubectl` context, `platform/bootstrap.sh --only kueue` done by the instructor.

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
export REG="$REGISTRY/team-a"     # REGISTRY: your registry host, from the sandbox outputs
docker tag gpu-probe:runtime $REG/gpu-probe:c011 && docker push $REG/gpu-probe:c011
export IMG=$(docker buildx imagetools inspect $REG/gpu-probe:c011 --format '{{json .Manifest}}' | jq -r '"'$REG'/gpu-probe@" + .digest')
echo $IMG
```

1.3 GPU route: see what CDI injects.

```bash
sudo nvidia-ctk cdi generate --output=/etc/cdi/nvidia.yaml
nvidia-ctk cdi list                                   # nvidia.com/gpu=0, =all, =GPU-<uuid>
docker run --rm --device nvidia.com/gpu=0 $IMG | tee probe.json
grep -E 'hostPath|containerPath' /etc/cdi/nvidia.yaml | head -20   # device nodes and libs mounted
```

1.4 Driver/CUDA compatibility, including one controlled failure.

```bash
DRIVER=$(nvidia-smi --query-gpu=driver_version --format=csv,noheader | head -1)   # CPU route: use 570.124.06
python ../tools/cuda_compat.py --driver $DRIVER --cuda 12.8 | tee compat.json
python ../tools/cuda_compat.py --driver $DRIVER --cuda 13.0      # predict before you run it
# Controlled failure: the toolkit enforces NVIDIA_REQUIRE_CUDA before the container starts.
docker run --rm --device nvidia.com/gpu=0 -e NVIDIA_REQUIRE_CUDA="cuda>=99.0" $IMG
#   -> "requirement error: unsatisfied condition: cuda>=99.0, please update your driver"
```

Record the image sizes, the injected devices and the error text. Then:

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
kubectl -n team-a get workloads -w           # Admitted=True, then the Job unsuspends
kubectl -n team-a logs job/gpu-probe | tail -1 > before.json
python scripts/record_evidence.py placement --job gpu-probe --namespace team-a
```

2.3 Borrowing: while team-a's probe runs, submit a second probe in team-a
(`scripts/render.sh $IMG | yq 'select(.metadata.name == "gpu-probe") | .metadata.name = "gpu-probe-2"' | kubectl apply -f -`).
It is admitted by borrowing team-b's idle GPU. Now submit one in team-b and
watch Kueue reclaim (preempt) the borrowed quota. Record the events:
`kubectl get events -n team-a --field-selector reason=Preempted`.

2.4 Prove the refusals. Each one must fail, and you must say which layer refused it.

```bash
scripts/denial_tests.sh $IMG                 # writes denials.json
python scripts/record_evidence.py denials --results denials.json
```

| Test | Expected refusal | Layer |
|---|---|---|
| D1 two GPUs in team-a | `exceeded quota: gpu-quota` | API server, ResourceQuota |
| D2 no toleration | Pending, `untolerated taint {nvidia.com/gpu}` | Scheduler |
| D3 wrong LocalQueue | Job stays suspended, workload inadmissible | Kueue admission |
| D4 `limits.nvidia.com/gpu` quota | rejected as invalid | API validation |
| D5 team-b calls team-a | timeout, team-a to team-a returns 200 | NetworkPolicy |

## Step 3 - Restart behavior (20 min)

```bash
POD=$(kubectl -n team-a get pod -l job-name=gpu-probe -o name | head -1)
kubectl -n team-a exec $POD -- kill 1        # container exits non-zero, restartPolicy OnFailure
kubectl -n team-a get $POD -w                 # RESTARTS 1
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
kubectl get $NODE -o jsonpath='{.status.allocatable.nvidia\.com/gpu}'; echo      # 1
kubectl label $NODE nvidia.com/device-plugin.config=time-sliced-4 --overwrite
sleep 60; kubectl get $NODE -o jsonpath='{.status.allocatable.nvidia\.com/gpu}'; echo  # 4
scripts/render.sh $IMG | yq 'select(.metadata.name == "shared-probe")' | kubectl apply -f -
kubectl -n team-a logs -l job-name=shared-probe | jq -r '.gpus[0].uuid' | sort | uniq -c   # 4 x same UUID
kubectl label $NODE nvidia.com/device-plugin.config=exclusive --overwrite
```

The quota and Kueue counted four GPUs. What isolation did the tenants lose?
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

- Job never starts: missing `kueue.x-k8s.io/queue-name` label, or LocalQueue in another namespace.
- Pod rejected by Pod Security: the namespaces enforce `restricted`; keep the securityContext blocks.
- D5 returns 200 cross-tenant: the CNI does not enforce NetworkPolicy (EKS: vpc-cni `enableNetworkPolicy`; kind 0.24+ enforces it).
- `allocatable` stays 1 after relabeling: the device plugin pod restarts per node; check `kubectl -n gpu-operator logs ds/nvidia-device-plugin-daemonset`.
