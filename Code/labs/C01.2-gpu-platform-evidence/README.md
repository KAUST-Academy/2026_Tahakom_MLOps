# Lab C01.2 - GPU Platform Evidence

**Day 1 - AI Infrastructure and GPU Platforms - 120 min + 30 min capstone thread**

You turn "the GPUs are fine" into evidence: real utilization versus apparent
utilization, an automated response to a GPU fault, a measured data path, the
checkpoint stall it implies, and a per-team showback table.

| Route | Step 1 utilization | Step 2 fault drill | Step 3 data path | Step 4 showback |
|---|---|---|---|---|
| GPU | live DCGM from two Jobs | fake Xid in the node kernel log, NPD sets the condition | Job on the GPU pool PVC | live Prometheus |
| CPU | `fixtures/recorded_dcgm.csv` (reference trace, labelled as such) | `--simulate-xid` patches the condition | laptop/kind disk | same CSV |

**Your own NVIDIA GPU (GeForce or RTX, on Windows with WSL2):** follow [OWN_GPU.md](OWN_GPU.md) together with this README.

Prerequisites: C01.1 done (namespaces `team-a`/`team-b`, LocalQueues, queues). Keep them after C01.1; if you
cleaned up, re-apply from the lab folder: `kubectl apply -f ../C01.1-gpu-container-isolation/manifests/00-namespaces.yaml -f ../C01.1-gpu-container-isolation/manifests/10-quota.yaml -f ../C01.1-gpu-container-isolation/manifests/20-kueue.yaml -f ../C01.1-gpu-container-isolation/manifests/30-priority.yaml`.
GPU route only: `platform/bootstrap.sh` with monitoring and GPU Operator, then
`kubectl -n monitoring port-forward svc/kps-kube-prometheus-stack-prometheus 9090 &` and `export PROM_URL=http://localhost:9090`
(stop it afterwards: `kill %1`). Step 3 runs the course image: `COURSE_IMAGE` from your instructor, or build it as in C02.1 Step 3.
The CPU route needs none of these.

## GPU route: requirements and run times

| Need | Value |
|---|---|
| GPU | 1 (2 run the Step 1 Jobs together), under 1 GB of memory used |
| Driver | 570.26 or newer; `tools/own_gpu_util.py` needs 580.65.06 (`.venv` has CUDA 13) |
| Disk | 20 GB for the benchmark volume |

Tested on 31 December 2026: 2 x RTX 4090 (48 GB each), driver 580.95.05 (CUDA 13.0), 46 vCPU, 98 GB RAM,
Ubuntu 22.04, a kind cluster with the real GPUs (nvkind). Command time only, without reading:

| Step | Time |
|---|---|
| 1 both Jobs on 2 GPUs | 5-6 min (one after the other on 1 GPU: about twice that) |
| 2.1-2.2 detector, fake Xid | 25 s |
| 2.3 remediation | 50 s |
| 3 storage Job, stall budget | 1 min |
| 4 showback | a few seconds |

## Step 1 - GPU_UTIL is not utilization (25 min)

```bash
cd labs/C01.2-gpu-platform-evidence
kubectl -n team-a create configmap gpu-load --from-file=workloads/gpu_load.py --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f workloads/util-pods.yaml        # two Jobs: together on 2 GPUs, one after the other on 1
# wait until both are Complete (~6 min), watch Grafana "NVIDIA DCGM Exporter" dashboard meanwhile
python tools/util_report.py --live --window 5m
# CPU route:
python tools/util_report.py --csv fixtures/recorded_dcgm.csv
```

Both Jobs show GPU_UTIL near 100 %. Only `matmul` has high SM_ACTIVE.

When SM_ACTIVE is unavailable, the live report shows power as context and marks the activity assessment as uncertain. Power cannot replace an SM measurement. There `tiny` can also read far
below 100 %, because the GPU waits between kernels; `python tools/own_gpu_util.py` (2.5 min) adds `onesm`, which does not.
Measured on an RTX 4090:

| Workload | GPU busy | Power |
|---|---|---|
| `matmul` | 100 % | 449 W |
| `onesm` | 100 % | 95 W |
| `tiny` | 21 % | 79 W |

Checkpoint: which metric would you put on a capacity dashboard, and which on an
alert for "a team is holding a GPU it does not use"?

## Step 2 - From Xid to quarantine (35 min)

2.1 Deploy Node Problem Detector with the GPU Xid rule and read the rule file.

```bash
kubectl apply -f manifests/npd-gpu-xid.yaml
kubectl -n kube-system rollout status ds/node-problem-detector
NODE=$(kubectl get nodes -l course.mlops/pool=gpu -o jsonpath='{.items[0].metadata.name}')
kubectl get node $NODE -o jsonpath='{.status.conditions[?(@.type=="GPUXidError")]}'; echo
```

2.2 Inject a fatal Xid line into that node's kernel log (GPU route).

```bash
kubectl debug node/$NODE -it --profile=sysadmin --image=busybox:1.37 -- \
  sh -c 'echo "NVRM: Xid (PCI:0000:00:1e): 79, pid=4242, GPU has fallen off the bus." > /dev/kmsg'
kubectl get node $NODE -o jsonpath='{.status.conditions[?(@.type=="GPUXidError")].status}'; echo   # True
```

On kind every node shares the host kernel, so every node gets the condition.
That is why the CPU route uses `--simulate-xid` on one node instead.

2.3 Remediate. Read `tools/remediate.py` first: what makes it refuse to return the node?

```bash
python tools/remediate.py --node $NODE                 # GPU route, acts on the real condition
python tools/remediate.py --node $NODE --simulate-xid  # CPU route
kubectl get node $NODE -o jsonpath='{.spec.taints}'; echo
```

Expected: detected, quarantined (taint + cordon), drained, reboot requested,
condition cleared, validated, returned to service. The C01.1 probe Job is
evicted during the drain and re-admitted by Kueue on another node, or waits.

## Step 3 - Data path and checkpoint stall (30 min)

```bash
# GPU route: run on the GPU pool against the PVC class you will train from
kubectl get storageclass                          # pick one: gp3 on AWS, standard on kind
export STORAGE_CLASS=standard
sed -e "s#COURSE_IMAGE#$COURSE_IMAGE#" -e "s#STORAGE_CLASS#$STORAGE_CLASS#" manifests/io-bench-job.yaml | kubectl apply -f -
kubectl -n team-a logs -f job/io-bench
# CPU route (the script bypasses the page cache: F_NOCACHE on macOS, fadvise on Linux):
python tools/io_bench.py --dir data/work/c012-bench --shards 8 --shard-mb 64 --ckpt-mb 512
# If it prints "page cache not bypassed", the record is labelled measured-cached: do not
# read its speeds as storage speeds. A GPU-route PVC typically gives 200-500 MB/s
# (the test VM's local disk: 1536 MB/s read, 1102 MB/s checkpoint write).

# Stall budget for the capstone's 66M DistilBERT and for a 7B model you might train later
python tools/stall_budget.py --params 66e6 --from-evidence --interval-min 10
python tools/stall_budget.py --params 7e9  --from-evidence --interval-min 30
```

Read the 7B line: a synchronous save on this storage costs `stall_pct` of every
interval. The async line is what Day 3 `dcp.async_save` buys you. If the read
bandwidth is below what a training step consumes, no GPU optimization on Day 6
will help: record that sentence in your evidence if it is true.

## Step 4 - Showback (15 min)

```bash
python tools/showback.py --range 1d                       # GPU route
python tools/showback.py --csv fixtures/recorded_dcgm.csv # CPU route
```

Allocated, used and busy GPU-hours per namespace. The efficiency column is
busy / allocated (busy requires SM_ACTIVE. Missing values appear as `unknown`. Coverage counts available metrics out of three and does not certify uninterrupted sampling). Who would you send the efficiency ticket to?

## Evidence

`utilization`, `remediation`, `io_benchmark`, `stall_budget`, `showback` in `evidence/C01.2/`.

```bash
make -C ../.. evidence-check LAB=C01.2
```

## Capstone thread (30 min, M1)

Add to your team repository: the NPD manifest under `deploy/platform/`, and a
`docs/platform-baseline.md` with your I/O numbers, stall budget and the driver
and CUDA versions from C01.1. M1 is accepted when `platform/verify-platform.sh` passes.

## Troubleshooting

- `DCGM_FI_PROF_SM_ACTIVE` missing: profiling metrics need the custom counters ConfigMap (`platform/helm-values/gpu-operator.yaml`) and are unavailable on GeForce and RTX cards and some vGPU/MIG setups.
- `dcgm-exporter` in `CrashLoopBackOff` with `could not find DCGM field`: a metric name in that ConfigMap does not exist in this DCGM version.
- `io-bench` creates no pod, `must be less than or equal to cpu limit of 1`: team-a's LimitRange sets that default; keep the CPU limit in the manifest.
- No `pod` label on DCGM series: the exporter's Kubernetes mapping needs the kubelet pod-resources socket; it is enabled by the GPU Operator.
- `kubectl debug --profile=sysadmin` denied: your role lacks node debug rights; ask the instructor to inject, or use the CPU route.
- Remediation stuck at drain: a PodDisruptionBudget is blocking; that is a finding, record it.
