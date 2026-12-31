# Lab C03.1 - Training, HPO and Recovery

**Day 3 - Training, Experiment Tracking and Model Management - 120 min + 30 min capstone thread**

You compare DDP with FSDP2 on the same workload, run a two-worker hyperparameter
study whose every trial is traceable in MLflow, check how optimistic the "best
trial" was, kill a worker mid-training and resume from an asynchronous
checkpoint, then freeze two candidates for C03.2.

| Route | Training comparison | HPO | Recovery |
|---|---|---|---|
| GPU | DistilBERT, 2 GPUs, `--bf16`, NCCL (`manifests/ddp-single-node.yaml`) | Indexed Job, 2 workers, PostgreSQL storage | same, on the PVC |
| CPU | tiny model, 2 processes, gloo (identical code path) | 2 local processes, journal file storage | same, on local disk |

Do not report GPU MFU or tokens/s from the CPU route; label CPU numbers as such.
Prerequisites: `make venv fixtures`. Cluster runs: `MLFLOW_TRACKING_URI=http://mlflow.mlops.svc:5000`
(set in the manifests), C01.1's namespaces and queues, and `COURSE_IMAGE` (C02.1 Step 3) for the HPO Job.

## GPU route: requirements and run times

| Need | Value |
|---|---|
| GPU | 2 on one node, 4 GB of memory used on each |
| Driver | 570.26 or newer for the GPU image (CUDA 12.8); 580.65.06 for `torchrun` from `.venv` (CUDA 13) |
| Cluster | 3 CPU and 12 GB of memory free on the GPU node |
| Disk | 11 GB for the GPU image, 60 GB for the two volumes |

Tested on 31 December 2026: 2 x RTX 4090 (48 GB each), driver 580.95.05 (CUDA 13.0), 46 vCPU, 98 GB RAM,
Ubuntu 22.04, a kind cluster with the real GPUs (nvkind). Command time only, without reading:

| Step | Time |
|---|---|
| 1 small model, both strategies | 45 s |
| 1 GPU image | 12-13 min the first time, with the push |
| 1 DistilBERT, both strategies | 7-8 min |
| 2 HPO, local | 2 min |
| 2 HPO, cluster | 1 min |
| 3 kill and resume, local | 50 s |
| 3 kill and resume, cluster | 3-4 min |
| 4 freeze candidates | 25 s |

## Step 1 - DDP versus FSDP2 (30 min)

```bash
cd labs/C03.1-training-hpo-recovery
mkdir -p out
torchrun --standalone --nproc_per_node 2 train/train.py --strategy ddp   --epochs 3 --summary out/ddp.json
torchrun --standalone --nproc_per_node 2 train/train.py --strategy fsdp2 --epochs 3 --summary out/fsdp2.json
python train/record.py compare --runs out/ddp.json out/fsdp2.json
mlflow ui --backend-store-uri sqlite:///../../mlflow.db --port 5055   # open both runs; read the tags
```

Use `--port 5055`: on macOS port 5000 is the AirPlay Receiver (the browser gets a 403) and 5001
is the course's local registry. Open http://127.0.0.1:5055, stop the UI with Ctrl-C.

GPU route, DistilBERT in the cluster. Once, the GPU image and the model volume (needs C01.1's namespaces and queues):

```bash
docker build -f ../../Dockerfile.gpu -t $REGISTRY/mlops-labs-gpu:dev ../.. && docker push $REGISTRY/mlops-labs-gpu:dev
export COURSE_GPU_IMAGE=$(docker buildx imagetools inspect $REGISTRY/mlops-labs-gpu:dev --format '{{json .Manifest}}' \
    | jq -r '"'$REGISTRY'/mlops-labs-gpu@" + .digest')
pip install huggingface_hub && python ../../scripts/fetch_assets.py --only distilbert
kubectl apply -f manifests/course-assets.yaml
kubectl -n team-a wait pod/assets-loader --for=condition=Ready --timeout=120s
kubectl -n team-a cp ../../assets/distilbert assets-loader:/assets/
kubectl -n team-a delete pod assets-loader
```

Then both strategies:

```bash
for S in ddp fsdp2; do
  sed -e "s#COURSE_GPU_IMAGE#$COURSE_GPU_IMAGE#" -e "s/STRATEGY/$S/g" -e "s/KILL_AT/-1/" manifests/ddp-single-node.yaml | kubectl apply -f -
  kubectl -n team-a wait --for=condition=Complete job/c031-train-$S --timeout=15m
  kubectl -n team-a logs job/c031-train-$S | grep '^{"run_id"' > out/$S.json
done
MLOPS_ROUTE=gpu python train/record.py compare --runs out/ddp.json out/fsdp2.json
```

DistilBERT on the test machine:

| Strategy | F1 | Samples/s | Peak memory, rank 0 |
|---|---|---|---|
| DDP | 0.9243 | 492 | 2221 MB |
| FSDP2 | 0.9243 | 316 | 1466 MB |

Same seed and data, so F1 matches. Read the throughput and memory columns:
FSDP2 shards parameters, gradients and optimizer state, so on a model that fits
one device it pays communication for memory it did not need. When does that
trade flip? (Model plus Adam state larger than one device's memory.)

In MLflow, find for one run: the data digests, the git SHA, the device, the
logged model id. That set is the lineage C04.1 will require before registering.

## Step 2 - Parallel, audited HPO (35 min)

```bash
python train/hpo.py search --study c031 --trials 6 --worker 1 &
python train/hpo.py search --study c031 --trials 6 --worker 2 &
wait
python train/hpo.py confirm --study c031 --seeds 1 2 3
```

GPU/cluster route: copy the PostgreSQL secret into your namespace, then run two workers as a Job:

```bash
kubectl get secret postgres-auth -n mlops -o json | jq '.metadata = {name: "postgres-auth", namespace: "team-a"}' | kubectl apply -f -
sed "s#COURSE_IMAGE#$COURSE_IMAGE#" manifests/hpo-workers.yaml | kubectl apply -f -
kubectl -n team-a wait --for=condition=Complete job/c031-hpo --timeout=15m
kubectl -n team-a logs -l job-name=c031-hpo --tail=3
```

Look at: pruned versus complete trials, the nested runs under each worker in
MLflow, and `selection_optimism` (best trial minus the mean of three fresh
seeds). Why is the best trial's score an optimistic estimate even though the
test set was never touched?

## Step 3 - Kill a worker, resume from a checkpoint (30 min)

Start from an empty checkpoint directory (`rm -rf ckpt/run1`): a leftover `latest` makes
the run resume at once and the kill never happens.

```bash
rm -rf ckpt/run1
torchrun --standalone --nproc_per_node 2 train/train.py --strategy ddp --epochs 3 --summary out/base.json
torchrun --standalone --nproc_per_node 2 --max-restarts 1 train/train.py --strategy ddp --epochs 3 \
  --ckpt-dir ckpt/run1 --ckpt-every 20 --kill-at-step 70 --summary out/recovered.json
cat ckpt/run1/latest        # step directory name, relative to --ckpt-dir
python train/record.py recovery --baseline out/base.json --recovered out/recovered.json --tolerance 0.01
```

GPU route: start from an empty volume, then the Step 1 Job with a kill at step 70:

```bash
kubectl -n team-a delete job/c031-train-ddp job/c031-train-fsdp2 pvc/c031-ckpt
sed -e "s#COURSE_GPU_IMAGE#$COURSE_GPU_IMAGE#" -e "s/STRATEGY/ddp/g" -e "s/KILL_AT/70/" manifests/ddp-single-node.yaml | kubectl apply -f -
kubectl -n team-a wait --for=condition=Complete job/c031-train-ddp --timeout=15m
kubectl -n team-a logs job/c031-train-ddp | grep -E 'injected failure|resumed from'
```

Read the log: rank 1 dies at step 70, torchrun restarts both ranks, training
resumes at step 60 from the last *complete* asynchronous save. Read the code
that guarantees "complete": `latest` is written only in the save future's
completion callback. Also read why checkpoints use their own process group.

Checkpoint: the recovered F1 is close to, not identical to, the baseline. Name
two pieces of state the checkpoint does not restore. (RNG state, the partial
data position inside a step.) Would you restore them for a 3-epoch run? For a
3-week run?

## Step 4 - Freeze candidates (15 min)

```bash
python train/hpo.py export --study c031
ls ../../artifacts/candidates/*/                       # model.pt, model.onnx, meta.json
make -C ../.. evidence-check LAB=C03.1
```

`baseline` uses default parameters, `selected` the best trial. Both carry run
id, model id and data digests. C03.2 decides between them; C05 serves the winner.

MLflow logs the PyTorch model with pickle serialization (it warns you).
Pickle executes code when loaded: the serving path uses the ONNX artifact,
and Day 10 adds signing. Note this in your risk register.

## Evidence

`training_comparison`, `hpo_study`, `recovery`, `candidates` in `evidence/C03.1/`.

## Capstone thread (30 min, M2)

Wire your C02.1 pipeline's `train` step to call `train/train.py` (or `core.py`)
and log to the course MLflow. M2 asks for "tracked training and a registry
candidate from the pipeline, not a notebook".

## Troubleshooting

- Every `torchrun` waits 75 s or more with `[c10d] The server socket ... has timed out, will retry`, and the Step 3 restart never resumes: your hostname resolves to a VPN/corporate/Tailscale address. In the dry run the same Mac ran Step 3 in one minute without the VPN and hung for good with Tailscale connected. Disconnect the VPN for this lab, or add `127.0.0.1 $(hostname)` to `/etc/hosts` (needs admin). `--local-addr 127.0.0.1` speeds plain runs but does not fix the restart.
- The `WARNING mlflow.pytorch` pickle message on every run is expected (see the note after Step 4).
- `code.git_sha` is tagged `-dirty` as soon as you have uncommitted edits; that is the intended signal.
- Restart fails with `Gloo connectFullMesh failed`: the restarted ranks read stale store keys. `setup()` in `train.py` gives every attempt its own prefix; keep it, and launch with `--standalone`.
- The training Job stays suspended: its CPU request is above its limit (team-a's default limit is 1) or above the queue's quota; see `kubectl -n team-a describe workload`.
- `operator torchvision::nms does not exist`: pip replaced the image's torch. Build from `Dockerfile.gpu`, which keeps its version.
- Hang at the first checkpoint: you removed `process_group=ckpt_pg`; async saves and training collectives must not share a group.
- `UnboundLocalError: loss` after resume: you resumed past a whole epoch; fixed in this code by tracking `last_loss`.
- MLflow `filesystem tracking backend is in maintenance mode`: use the SQLite default from `mlopslab.tracking`, or the course server.
