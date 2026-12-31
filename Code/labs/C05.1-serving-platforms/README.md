# Lab C05.1 - Serving Platform Comparison

**Day 5 - Production Model Serving - 120 min + 30 min capstone thread**

One reviewed model (the C03.2 winner, ONNX), three platforms: Triton (with a
tokenizer + model ensemble so clients send text), KServe running Triton, and
Ray Serve with `@serve.batch`. One benchmark protocol (`bench/protocol.yaml`):
the same model file, CPUs, replicas, batching policy, warm-up, concurrency
sweep, repeats, network path and latency objective for every platform, one
platform running at a time. You record the knee of each latency/throughput
curve (median of three repeats), the lines of configuration each platform cost,
and the three request contracts: online, batch and asynchronous. The Triton model repository you build is reused on
Days 6, 8 and in the capstone.

| Route | Triton | KServe | Ray Serve |
|---|---|---|---|
| GPU | `nvcr.io/nvidia/tritonserver:<TRITON>-py3`, `--device gpu` | InferenceService, GPU request | KubeRay or local, on the CPU (`ray/app.py` has no GPU code) |
| CPU | same image, `KIND_CPU` | same, CPU | local `serve run` |

`TRITON` comes from `platform/versions.env`. Prerequisites: C03.2 decided a winner (the commands use
`artifacts/candidates/baseline/model.onnx` from C03.1 Step 4; `scripts/seed_cluster_model.py` makes one if it is missing);
`pip install "ray[serve]"` for Ray, and then `pip install "protobuf<7"` (Ray pulls protobuf 7, which breaks `kfp`).

**CPU laptop route.** The Triton image is 9.5 GB (arm64), and KServe's predictor runs the same image, pinned by digest
in `kserve/inferenceservice-triton.yaml` (C04.2's digest policy refuses tags in `team-a`): Steps 2 and 3 are read-only
unless the class VM has them pre-pulled. On a laptop you compare **Ray Serve and the reference server** (`--target ref`,
`mlopslab.serve`) at the same declared CPUs and replicas, and score the batch with `--target local`: see the "CPU route" lines
in Steps 4-6. The evidence then records Ray against the reference, not against Triton.

Pinning: Linux pins the server and the load generator to separate cores; macOS has no `taskset`, so leave the pins empty
and declare `--cpus unpinned` on every run (server and generator then share cores: the curves fall after the knee because
of client contention, not only the server).

```bash
SRV_PIN=(taskset -c 0,1); LOAD_PIN=(taskset -c 2,3); CPUS=2        # Linux
# macOS:  SRV_PIN=(); LOAD_PIN=(); CPUS=unpinned
```

## Requirements and run times

| Need | Value |
|---|---|
| CPU | 4 cores: 2 for the server, 2 for the load generator |
| GPU | only for the GPU sweep of Step 2: 1, under 1 GB of memory used |
| Driver | 580 or newer for the Triton image on a GPU (CUDA 13) |
| Cluster, Step 3 | 3 CPU and 5 GB of memory free in `team-a`, `COURSE_IMAGE` (C02.1 Step 3) |
| Disk | 15 GB for the Triton image, again in the cluster for Step 3 |

Tested on 31 December 2026: 2 x RTX 4090 (48 GB each), driver 580.95.05 (CUDA 13.0), 46 vCPU, 98 GB RAM,
Ubuntu 22.04, a kind cluster with the real GPUs (nvkind). Command time only, without reading:

| Step | Time |
|---|---|
| 1 build the repository | 1 s |
| 2 Triton sweep, CPU | 7 min |
| 2 Triton sweep, GPU | 7 min |
| 3 KServe start and sweep | 8 min, with the image already pulled |
| 4 Ray Serve sweep | 8 min |
| 5 contracts | 5 s |
| 6 compare | 1 s |

## Step 1 - Build the repository and read it (15 min)

```bash
cd labs/C05.1-serving-platforms
python build_repository.py --model ../../artifacts/candidates/baseline/model.onnx --device cpu --out model_repository
#   GPU route: --device gpu (and --trt for the TensorRT accelerator; Day 6 measures it)
find model_repository -maxdepth 3 | sort
```

Read the three `config.pbtxt` files. Where are: dynamic batching, the exact
version served, warm-up, and the ensemble wiring? Why does the tokenizer run
inside Triton instead of the client?

Then read `bench/protocol.yaml`. A comparison is only as fair as its least
controlled condition: find, for each platform, where its CPUs, replicas and
batching policy are set so that they match (Triton `instance_group` and
`dynamic_batching`, Ray `num_replicas` and `@serve.batch`, KServe
`resources`). `compare.py` refuses results with a different protocol hash or
model digest and flags different CPUs, replicas or network paths.

## Step 2 - Triton (25 min)

```bash
source ../../platform/versions.env
docker run -d --name triton --cpuset-cpus 0,1 -p 8000:8000 -p 8001:8001 -p 8002:8002 \
  -v $PWD/model_repository:/models nvcr.io/nvidia/tritonserver:${TRITON}-py3 \
  tritonserver --model-repository=/models --strict-model-config=true
curl -s localhost:8000/v2/health/ready -o /dev/null -w '%{http_code}\n'      # 200
curl -s localhost:8000/v2/models/icop_intent | jq .
"${LOAD_PIN[@]}" python bench/load.py --target triton --url http://localhost:8000 \
  --model-file model_repository/icop_intent_onnx/1/model.onnx --cpus "$CPUS" --replicas 2 --out results/triton.json
curl -s localhost:8002/metrics | grep -E 'nv_inference_(count|exec_count)\{model="icop_intent_onnx"'
```

GPU route: the same sweep with the model on one GPU. Declare it with `--gpu`: `compare.py` does not rank it against the CPU runs.

```bash
docker stop triton
python build_repository.py --model ../../artifacts/candidates/baseline/model.onnx --device gpu --out model_repository_gpu
docker run -d --name triton-gpu --gpus device=0 --cpuset-cpus 0,1 -p 8000:8000 \
  -v $PWD/model_repository_gpu:/models nvcr.io/nvidia/tritonserver:${TRITON}-py3 \
  tritonserver --model-repository=/models --strict-model-config=true
"${LOAD_PIN[@]}" python bench/load.py --target triton --url http://localhost:8000 --gpu "1 GPU" \
  --model-file model_repository_gpu/icop_intent_onnx/1/model.onnx --cpus "$CPUS" --replicas 2 --out results/triton_gpu.json
docker rm -f triton-gpu && docker start triton
```

For a model this small, is the GPU knee higher? Which part of the request does the GPU not speed up?

About 8 minutes: 9 levels x 15 s x 3 repeats plus warm-up (`--quick` for a
1-repeat rehearsal that `compare.py` will not rank). Average batch size at your knee = `nv_inference_count / nv_inference_exec_count`
for `icop_intent_onnx`. For gRPC numbers use `perf_analyzer -m icop_intent_onnx
-i grpc --concurrency-range 1:64:8 --shape input_ids:64 --shape attention_mask:64`.

## Step 3 - KServe (25 min)

```bash
kubectl create ns team-a --dry-run=client -o yaml | kubectl apply -f -      # C01.1 creates it; harmless if it exists
kubectl apply -f kserve/inferenceservice-triton.yaml
kubectl -n team-a wait pod/repo-loader --for=condition=Ready --timeout=120s
kubectl -n team-a cp model_repository repo-loader:/mnt/models/
kubectl -n team-a get isvc icop-intent-triton -w                 # READY True
D=$(jq -r .onnx_digest model_repository/REPOSITORY.json)    # the file you copied into the PVC
sed -e "s#COURSE_IMAGE#$COURSE_IMAGE#" -e "s#ONNX_DIGEST#$D#" kserve/bench-pod.yaml | kubectl apply -f -
kubectl -n team-a wait pod/bench --for=jsonpath='{.status.phase}'=Succeeded --timeout=20m      # about 8 minutes
kubectl -n team-a logs bench > results/kserve.json && jq .knee results/kserve.json
kubectl -n team-a delete pod bench
```

The client runs in a pod and calls the ClusterIP Service: a `kubectl
port-forward` would add a hop through the API server and `compare.py` marks it
not comparable. For a fair pair, run Triton's sweep from a pod too (cluster
route) or compare KServe only with itself across settings. Which differences
remain that the protocol cannot remove (the KServe predictor wrapper, the
Service hop), and do they matter at your knee?

## Step 4 - Ray Serve (20 min)

```bash
docker stop triton                                   # one platform at a time; Ray uses port 8000 too (no Triton on the CPU route: skip)
(cd ray && MODEL_PATH=../../../artifacts/candidates/baseline/model.onnx "${SRV_PIN[@]}" serve run app:app) &
sleep 20                                             # wait for "Deployed app"
"${LOAD_PIN[@]}" python bench/load.py --target ray --url http://localhost:8000 \
  --model-file ../../artifacts/candidates/baseline/model.onnx --cpus "$CPUS" --replicas 2 --out results/ray.json
kill %1; ray stop --force                            # `serve shutdown` fails with token authentication on Ray 2.60
docker start triton                                  # Triton back for Step 5 (not on the CPU route)
```

Ray's batching lives in your code (`@serve.batch(max_batch_size=32,
batch_wait_timeout_s=0.002)`, the protocol's policy). The model digest matches
Triton's only because `build_repository.py` copied the same file: check it in
both result files. What would you have to write yourself to get Triton's
per-model version policy and metrics?

## Step 5 - Three contracts (20 min)

```bash
python contracts/batch_score.py --input ../../data/fixtures/test.parquet --out results/scored.parquet \
  --target triton --url http://localhost:8000 --batch 64                     # CPU route: --target local
# port 8081, not 8080: 8080 is the Airflow/other labs' port
(cd ../.. && MODEL_PATH=artifacts/candidates/baseline/model.onnx uvicorn mlopslab.serve:app --port 8081 --workers 2 &)
MODEL_URL=http://localhost:8081 uvicorn contracts.async_jobs:app --port 8090 &
python contracts/check_contracts.py --online http://localhost:8081 --online-target ref \
  --jobs http://localhost:8090 --batch-meta results/scored.json --out results/contracts.json
```

Stop the two servers when you are done (`kill %2 %3`, or `pkill -f "uvicorn mlopslab.serve"`; the first one was started in a subshell, so use the pkill form if `jobs` does not list it).

Online: answer within a deadline or fail fast (`504` in milliseconds, not a
hang). Batch: throughput, idempotent output digest. Async: `202` + `Location`,
and a retried submit with the same `Idempotency-Key` returns the same job.

## Step 6 - Compare and record (15 min)

```bash
python compare.py --results results/triton.json results/kserve.json results/ray.json \
  --repo model_repository/REPOSITORY.json --contracts results/contracts.json
# CPU route: the reference server (started with --workers 2 above) is the second platform, declared with the same replicas
"${LOAD_PIN[@]}" python bench/load.py --target ref --url http://localhost:8081 --cpus "$CPUS" --replicas 2 --out results/ref.json
python compare.py --results results/ray.json results/ref.json \
  --repo model_repository/REPOSITORY.json --contracts results/contracts.json
make -C ../.. evidence-check LAB=C05.1
```

`compare.py` first checks comparability (protocol hash, model digest, CPUs,
replicas, network path) and stops with the reason if a run differs. The table
you will remember: median knee throughput per platform with its min-max over
the repeats, against lines of configuration and the features you got without
code (batching, versioning, metrics, warm-up). If two knees' ranges overlap,
the honest statement is "no difference at this load", not a ranking.

On the test machine (Triton on the GPU and KServe ran under other conditions, so `compare.py` does not rank them with the rest):

| Platform | Knee | Requests/s | p99 |
|---|---|---|---|
| Triton, CPU | 1 | 212 | 5.5 ms |
| Ray Serve, CPU | 2 | 115 | 39.9 ms |
| KServe, CPU, ClusterIP | 1 | 191 | 6.3 ms |
| Triton, GPU | 8 | 1204 | 11.4 ms |

## Evidence

`platforms`, `contracts` in `evidence/C05.1/`.

## Capstone thread (30 min, M4)

Commit `model_repository/` (without the ONNX file: the CI job builds it from
the registry version) and the KServe manifest into your deploy repository.

## Troubleshooting

- Triton stops with `indices element out of data bounds` while it warms up: `random_data` ids lie outside the vocabulary and the CPU provider refuses them. Keep `zero_data` for `input_ids`.
- `violates PodSecurity "restricted"` for a load test pod: use `kserve/bench-pod.yaml`, not `kubectl run`.
- `icop_tokenizer` fails to load: the Triton Python backend image must match the server image; use the full `-py3` image, not `-min`.
- KServe `storageUri pvc://...` not found: the path is `<pvc-name>/<dir>`; the repository root must contain the model folders.
- Load generator saturates before the server: the protocol pins the generator to other cores (`taskset -c 2,3`); on a 2-vCPU machine run it on another machine. Do not lower the levels for one platform only.
- `compare.py` stops with NOT COMPARABLE: read the reason; rerun the odd one out under the protocol rather than passing `--allow-incomparable`.
- `taskset: command not found` (macOS): use the course image or the sandbox; on a laptop without pinning, declare it (`--cpus unpinned`) on every run.
