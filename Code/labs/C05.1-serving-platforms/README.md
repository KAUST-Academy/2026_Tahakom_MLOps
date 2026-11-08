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
| GPU | `nvcr.io/nvidia/tritonserver:<TRITON>-py3`, `--device gpu` | InferenceService, GPU request | KubeRay or local, `num_gpus` |
| CPU | same image, `KIND_CPU` | same, CPU | local `serve run` |

`TRITON` comes from `platform/versions.env`. Prerequisites: C03.2 decided a winner; `pip install "ray[serve]"` for Ray.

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
taskset -c 2,3 python bench/load.py --target triton --url http://localhost:8000 \
  --model-file model_repository/icop_intent_onnx/1/model.onnx --cpus 2 --replicas 2 --out results/triton.json
curl -s localhost:8002/metrics | grep -E 'nv_inference_(count|exec_count)\{model="icop_intent_onnx"'
```

About 8 minutes: 9 levels x 15 s x 3 repeats plus warm-up (`--quick` for a
1-repeat rehearsal that `compare.py` will not rank). Average batch size at your knee = `nv_inference_count / nv_inference_exec_count`
for `icop_intent_onnx`. For gRPC numbers use `perf_analyzer -m icop_intent_onnx
-i grpc --concurrency-range 1:64:8 --shape input_ids:64 --shape attention_mask:64`.

## Step 3 - KServe (25 min)

```bash
kubectl apply -f kserve/inferenceservice-triton.yaml
kubectl -n team-a wait pod/repo-loader --for=condition=Ready --timeout=120s
kubectl -n team-a cp model_repository repo-loader:/mnt/models/
kubectl -n team-a get isvc icop-intent-triton -w                 # READY True
D=$(jq -r .onnx_digest model_repository/REPOSITORY.json)    # the file you copied into the PVC
kubectl -n team-a run bench --rm -i --restart=Never --image "$COURSE_IMAGE" -- sh -c \
  "cd /course/labs/C05.1-serving-platforms && python bench/load.py --target kserve \
   --url http://icop-intent-triton-predictor.team-a --network-path cluster-ip --cpus 2 --replicas 2 \
   --model-digest $D --out /tmp/k.json >/dev/null && cat /tmp/k.json" > results/kserve.json
```

The client runs in a pod and calls the ClusterIP Service: a `kubectl
port-forward` would add a hop through the API server and `compare.py` marks it
not comparable. For a fair pair, run Triton's sweep from a pod too (cluster
route) or compare KServe only with itself across settings. Which differences
remain that the protocol cannot remove (the KServe predictor wrapper, the
Service hop), and do they matter at your knee?

## Step 4 - Ray Serve (20 min)

```bash
docker stop triton                                   # one platform at a time; Ray uses port 8000 too
cd ray && MODEL_PATH=../../../artifacts/candidates/baseline/model.onnx taskset -c 0,1 serve run app:app &
cd .. && taskset -c 2,3 python bench/load.py --target ray --url http://localhost:8000 \
  --model-file ../../artifacts/candidates/baseline/model.onnx --cpus 2 --replicas 2 --out results/ray.json
serve shutdown -y && docker start triton             # Triton back for Step 5
```

Ray's batching lives in your code (`@serve.batch(max_batch_size=32,
batch_wait_timeout_s=0.002)`, the protocol's policy). The model digest matches
Triton's only because `build_repository.py` copied the same file: check it in
both result files. What would you have to write yourself to get Triton's
per-model version policy and metrics?

## Step 5 - Three contracts (20 min)

```bash
python contracts/batch_score.py --input ../../data/fixtures/test.parquet --out results/scored.parquet \
  --target triton --url http://localhost:8000 --batch 64
(cd ../.. && MODEL_PATH=artifacts/candidates/baseline/model.onnx uvicorn mlopslab.serve:app --port 8080 &)
MODEL_URL=http://localhost:8080 uvicorn contracts.async_jobs:app --port 8090 &
python contracts/check_contracts.py --online http://localhost:8080 --online-target ref \
  --jobs http://localhost:8090 --batch-meta results/scored.json --out results/contracts.json
```

Online: answer within a deadline or fail fast (`504` in milliseconds, not a
hang). Batch: throughput, idempotent output digest. Async: `202` + `Location`,
and a retried submit with the same `Idempotency-Key` returns the same job.

## Step 6 - Compare and record (15 min)

```bash
python compare.py --results results/triton.json results/kserve.json results/ray.json \
  --repo model_repository/REPOSITORY.json --contracts results/contracts.json
make -C ../.. evidence-check LAB=C05.1
```

`compare.py` first checks comparability (protocol hash, model digest, CPUs,
replicas, network path) and stops with the reason if a run differs. The table
you will remember: median knee throughput per platform with its min-max over
the repeats, against lines of configuration and the features you got without
code (batching, versioning, metrics, warm-up). If two knees' ranges overlap,
the honest statement is "no difference at this load", not a ranking.

## Evidence

`platforms`, `contracts` in `evidence/C05.1/`.

## Capstone thread (30 min, M4)

Commit `model_repository/` (without the ONNX file: the CI job builds it from
the registry version) and the KServe manifest into your deploy repository.

## Troubleshooting

- `icop_tokenizer` fails to load: the Triton Python backend image must match the server image; use the full `-py3` image, not `-min`.
- KServe `storageUri pvc://...` not found: the path is `<pvc-name>/<dir>`; the repository root must contain the model folders.
- Load generator saturates before the server: the protocol pins the generator to other cores (`taskset -c 2,3`); on a 2-vCPU machine run it on another machine. Do not lower the levels for one platform only.
- `compare.py` stops with NOT COMPARABLE: read the reason; rerun the odd one out under the protocol rather than passing `--allow-incomparable`.
- `taskset: command not found` (macOS): use the course image or the sandbox; on a laptop without pinning, declare it (`--cpus unpinned`) on every run.
