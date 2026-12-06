# Lab C08.1 - Tiered Architecture and Caching

**Day 8 - Scalable AI Systems - 120 min + 30 min capstone thread**

You split the intent service into three tiers with written contracts (ingress,
prediction, results), put a version-aware cache in the ingress, measure what it
saves on a realistic repeated workload, prove that a model version change can
never serve a stale answer, then stop the prediction tier and observe how the
other tiers behave: bounded retry, a circuit breaker, cached answers in
degraded mode, and fast failure for everything else. You replace the prediction
tier with Triton by configuration only. Finally you move inference to an edge
node: local inference, results stored and forwarded through an uplink outage,
and model updates installed only when their digest verifies.

| Route | Prediction tier | Cache |
|---|---|---|
| Cluster | the C04.2 Helm release (reference server) and the C05.1 KServe/Triton service | Redis (`REDIS_URL`, Bitnami chart or the course Redis) |
| CPU | `uvicorn mlopslab.serve:app` and, for the replacement, Triton in Docker | in-memory LRU (same interface) |

**Prerequisite:** `artifacts/candidates/baseline/model.onnx` from C03.1 Step 4 (`make fixtures` does not
create it). If you do not have it, the 20-second shortcut from the `Code/` folder:

```bash
python labs/C03.1-training-hpo-recovery/train/hpo.py search --study c031 --trials 2 --worker 1 \
  && python labs/C03.1-training-hpo-recovery/train/hpo.py export --study c031
```

## Step 1 - Contracts (15 min)

Read `contracts/*.schema.json` and `tiers/ingress.py`. For each tier: what it
owns, what it promises, what it must never do (the ingress never runs a model;
the result tier never sits on the latency path). Then:

```bash
cd labs/C08.1-tiers-and-caching
python bench/cache_bench.py contracts
```

## Step 2 - Run the tiers and measure the cache (25 min)

```bash
(cd ../.. && MODEL_PATH=artifacts/candidates/baseline/model.onnx MODEL_VERSION=1 uvicorn mlopslab.serve:app --port 8080 &)
uvicorn tiers.results:app --port 9301 &
PREDICTOR_URL=http://localhost:8080 RESULTS_URL=http://localhost:9301 uvicorn tiers.ingress:app --port 9300 &
CACHE=off PREDICTOR_URL=http://localhost:8080 RESULTS_URL=http://localhost:9301 uvicorn tiers.ingress:app --port 9310 &
python bench/cache_bench.py cache --requests 3000
```

The predictor runs in a subshell, so `kill %1` will not find it. To stop or restart a tier by hand:
`pkill -f "mlopslab.serve:app"` (predictor, port 8080), `pkill -f "tiers.ingress:app"`, `pkill -f "tiers.results:app"`.
Port 8080 is often taken (ssh tunnels, proxies); check with `lsof -i :8080` first.

The workload is Zipf-distributed (a few questions are very common). Expected:
a hit rate of about three quarters and the prediction tier receiving roughly a
quarter of the calls. On a laptop all tiers and the load generator share the
CPU, so the median improves and the tail may not: the honest headline is
upstream calls saved. In the cluster, record the latency too.

Read `tiers/cache.py`: why does the key contain the tokenizer version, and why
does normalization run before hashing?

## Step 3 - Change the model version (15 min)

Restart the prediction tier with `MODEL_VERSION=2`: `pkill -f "mlopslab.serve:app"`, then the same
command as in Step 2 with `MODEL_VERSION=2` (cluster: bump `model.version`
in the Helm values and let Argo CD roll it), then:

```bash
python bench/cache_bench.py version --ingress http://localhost:9300 --predictor http://localhost:8080
```

Every response carries version 2, and the first requests after the switch are
misses: invalidation is structural (the version is in the key), not a purge
job you might forget.

## Step 4 - Stop the prediction tier (20 min)

```bash
python bench/cache_bench.py failure --ingress http://localhost:9300   # then stop the predictor within a second
#   in a second terminal:  pkill -f "mlopslab.serve:app"
```

Expected: popular questions are still answered from cache, marked
`degraded: true`; everything else fails in tens of milliseconds with `503` and
`Retry-After`; after five failures the breaker opens and the ingress stops
calling upstream for 10 s. Is answering from cache while the model is down
acceptable for intent routing? Would it be for a fraud score? Write the rule.

## Step 5 - Replace the prediction tier (10 min)

Needs the C05.1 `model_repository` (C05.1 Step 1) and the pinned tag: `set -a; . ../../platform/versions.env; set +a`
sets `TRITON`. The image is large (about 9 GB); on a laptop without it, skip the step and declare that instead of
leaving a placeholder: `python bench/cache_bench.py failure --ingress http://localhost:9300 --not-run "no Triton image on this laptop"`
(the record is then labelled `not-run`).

```bash
docker run -d --name triton -p 8000:8000 -v $PWD/../C05.1-serving-platforms/model_repository:/models \
  nvcr.io/nvidia/tritonserver:${TRITON}-py3 tritonserver --model-repository=/models
PREDICTOR_KIND=triton PREDICTOR_URL=http://localhost:8000 RESULTS_URL=http://localhost:9301 \
  uvicorn tiers.ingress:app --port 9320 &
python bench/cache_bench.py failure --ingress http://localhost:9320 --replaced-by "triton (KServe v2 protocol)"
```

No ingress code changed: only the configuration. That is the test of a contract.

## Step 6 - Hybrid placement: an edge node (25 min)

A branch kiosk or a camera gateway cannot wait for the network. The edge node
in `edge/edge_node.py` runs the same ONNX model locally, writes every result to
an on-disk outbox first and forwards it to the result tier (PUT by request id,
idempotent), and pulls model updates from a channel (object-store stand-in)
whose manifest carries the digest. Keep the result tier from Step 2 running.

```bash
M=../../artifacts/candidates/baseline/model.onnx
python edge/edge_node.py publish --model "$M" --version 1
python edge/edge_node.py run --requests 600 --outage 150:400 --update-at 250
python edge/edge_node.py publish --model "$M" --version 2
python edge/edge_node.py run --requests 100 --update-at 50
python edge/edge_node.py publish --model "$M" --version 3 --tamper
python edge/edge_node.py run --requests 50 --update-at 1 --record
```

Expected: local p95 well under a millisecond; 250 requests served during the
outage with the outbox growing to about 250 and draining to 0 afterwards; every
result in the result tier exactly once; v1 installed at start
(the update check during the outage is deferred and reports `offered: null`), v2 installed, v3 rejected for a digest mismatch while v2 keeps serving.
`--outage` cuts the uplink in software; stop the result tier for real instead
and the node behaves the same way.

Questions:

1. Run once more with `--spool-max 100 --outage 0:300`. What did the node
   drop, and is "drop oldest" right for intent results? For an audit log?
2. The node installed v2 after verifying the digest from the manifest. Who
   could still have changed both the file and the manifest, and what does the
   Day 4 cosign signature add?
3. Which decisions in this lab belong at the edge (latency, availability,
   data that may not leave the site) and which stay in the cloud (the registry,
   durable results, retraining)?

## Evidence

`tier_contracts`, `cache_benchmark`, `tier_replacement`, `edge_node` in `evidence/C08.1/`.

## Capstone thread (30 min, M4)

The capstone's event path is this design with Kafka between the tiers: the
consumer (ingress role) reads `support.requests`, the prediction tier is
KServe + Triton, the result tier writes `support.predictions` and a DLQ.
