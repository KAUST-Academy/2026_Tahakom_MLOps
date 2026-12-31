# Lab C05.2 - Secure Serving Batches

**Day 5 - Production Model Serving - 120 min + 30 min capstone thread**

You find the batching configuration that meets a p99 objective, overload the
service and prove it sheds the right traffic and recovers, then put a gateway
in front of the model that authenticates, authorizes per model and tenant,
limits, sets deadlines and writes an audit log with no tokens or raw personal
data in it.

| Route | Batching search | Priority under overload | Gateway |
|---|---|---|---|
| GPU | Triton Model Analyzer (`triton/ma.yaml`) | Triton `priority_levels` (`triton/priority.pbtxt`) | Envoy Gateway (`envoy-gateway/`) + the Python gateway |
| CPU | `tools/batching_sweep.py` on the reference server | gateway priority admission | Python gateway (`gateway/app.py`) |

Prerequisite: C03.1 Step 4 (`artifacts/candidates/baseline/model.onnx`), which `make fixtures`
does not create. If you skipped it:
`(cd ../C03.1-training-hpo-recovery && python train/hpo.py search --study c031 --trials 6 && python train/hpo.py export --study c031)`.
Ports 8080 and 9000 must be free (corporate proxies and ssh forwards like 8080).

## Requirements and run times

| Need | Value |
|---|---|
| GPU | only for Model Analyzer in Step 1: 1, under 2 GB of memory used |
| Driver | 580 or newer (the Triton images have CUDA 13) |
| Cluster route, Step 2 | `platform/bootstrap.sh` with `envoy-gateway`, the C04.2 staging release |
| Disk | 30 GB for the two Triton images (server and SDK) |

Tested on 31 December 2026: 2 x RTX 4090 (48 GB each), driver 580.95.05 (CUDA 13.0), 46 vCPU, 98 GB RAM,
Ubuntu 22.04, a kind cluster with the real GPUs (nvkind). Command time only, without reading:

| Step | Time |
|---|---|
| 1 batching sweep | 1 min |
| 1 Model Analyzer | 5 min |
| 2 security matrix, Python gateway | 5 s |
| 2 security matrix, Envoy Gateway | 30 s |
| 3 overload | 25 s |
| 3 priorities inside Triton | 2 min |

## Step 1 - Batching under a latency objective (30 min)

```bash
cd labs/C05.2-secure-serving
python tools/batching_sweep.py --slo-ms 50 --concurrency 16                 # CPU route
```

GPU route, Triton Model Analyzer. It starts one Triton container per configuration, so it needs the Docker socket:

```bash
source ../../platform/versions.env; mkdir -p ma
python ../C05.1-serving-platforms/build_repository.py --model ../../artifacts/candidates/baseline/model.onnx --device gpu --out ma/models
# the search starts at max_batch_size 1: a larger preferred size or warm-up batch would stop it there
sed -i -e '/preferred_batch_size/d' -e 's/^    batch_size: 8/    batch_size: 1/' ma/models/icop_intent_onnx/config.pbtxt
sed -e "s#WORKDIR#$PWD/ma#" -e "s#TRITON_TAG#$TRITON#" triton/ma.yaml > ma/ma.yaml
docker run --rm --gpus device=0 --network host -v /var/run/docker.sock:/var/run/docker.sock -v $PWD/ma:$PWD/ma -w $PWD/ma \
  nvcr.io/nvidia/tritonserver:${TRITON}-py3-sdk model-analyzer profile -f ma.yaml
ls ma/results ma/reports/summaries/icop_intent_onnx      # the metrics as CSV, the summary as PDF
```

If the sweep prints `WARNING: no configuration meets the ... SLO` (likely on a busy or slow
laptop: 50 ms p99 at concurrency 16 may be out of reach; the test machine reached 67 ms), say so in your notes and rerun with
`--slo-ms 100`. The rerun replaces the record, so keep the first one (`slo_met: false`) before you rerun:
`mkdir -p results && cp ../../evidence/C05.2/batching_sweep.json results/batching_sweep_slo50.json`. Record the top three
configurations (throughput and p99 from the sweep; memory only from Model Analyzer on the GPU route). Why does a
larger `max_wait_ms` raise throughput and also raise the latency floor? At
concurrency 1, what does batching buy you? (Nothing: batching needs concurrent arrivals.)

## Step 2 - The gateway and the security matrix (35 min)

```bash
python tools/issue_token.py keys
(cd ../.. && MODEL_PATH=artifacts/candidates/baseline/model.onnx MODEL_VERSION=1 uvicorn mlopslab.serve:app --port 8080 &)
GATEWAY_PUBLIC_KEY=keys/public.pem GATEWAY_POLICY=gateway/policy.yaml \
  uvicorn gateway.app:app --port 9000 > gateway.log 2>&1 &
python tools/security_matrix.py --gateway http://localhost:9000 --audit-log gateway.log
```

`keys/private.pem` and `gateway.log` are local only: do not `git add` them (the repo ignores them).
When you are done with Steps 2-3 stop both servers (ports 8080 and 9000 are reused by later labs):

```bash
pkill -f 'uvicorn gateway.app:app'; pkill -f 'uvicorn mlopslab.serve:app --port 8080'
```

Read `gateway/app.py` top to bottom. For each row of the matrix, name the line
that refuses it. Then read `gateway.log`: the PII request is logged as
`pii_kinds: ["national_id", "phone"]` with no values, and the tenant comes from
the token even when the client forged `x-tenant-id`.

Cluster route, Envoy Gateway in front of the C04.2 staging release (missing? `scripts/staging_release.sh`):

```bash
kubectl -n team-a-staging create configmap jwks --from-file=jwks=keys/jwks.json
kubectl apply -f envoy-gateway/gateway.yaml -f envoy-gateway/model-server-netpol.yaml
kubectl -n gateway wait gateway/inference --for=condition=Accepted --timeout=2m
kubectl -n envoy-gateway-system port-forward "$(kubectl -n envoy-gateway-system get svc -o name \
  -l gateway.envoyproxy.io/owning-gateway-name=inference)" 9100:80 &
python tools/security_matrix.py --gateway http://localhost:9100 --envoy
sed "s#COURSE_IMAGE#$COURSE_IMAGE#" envoy-gateway/direct-call.yaml | kubectl apply -f -
kubectl -n team-b wait pod/direct-call --for=jsonpath='{.status.phase}'=Succeeded --timeout=2m
kubectl -n team-b logs direct-call                     # PASS: direct call blocked
kubectl -n team-b delete pod direct-call; kill %1
```

Which rows does Envoy cover without code, and which two controls of the Python gateway are missing here?

## Step 3 - Overload, shedding and recovery (30 min)

```bash
python tools/overload.py --gateway http://localhost:9000 --seconds 20 --t2-concurrency 120 --t1-concurrency 4
```

Expected: tier 1 keeps a 100 % success rate and an allowed request succeeds right after the
burst. Tier 2 is turned away two ways: `429` from the tenant's token bucket (it runs first, so with
120 clients most rejections are `429`, e.g. about 6500 x 429 against about 80 x 503) and `503` with
`Retry-After` once in-flight requests pass `max_inflight - reserved_for_tier1`. Read the per-code
counts that `overload.py` prints: find the `503` row and explain why the `429`s outnumber it
(rate limit before admission). Tier 1's p99 (over a second here) sits above the policy's
`default_deadline_ms`: admission protects success rate, not latency.

Now look at tier 1's p99. Admission protected its *success rate*, not its
*latency*: tier-1 requests still queue behind tier-2 requests already inside the
model server. Latency protection needs priority inside the server. GPU route: Triton serves `slow_intent`, a stand-in
that takes 10 ms per batch, with the queue policy of `triton/priority.pbtxt`:

```bash
source ../../platform/versions.env
rm -rf model_repository; mkdir model_repository; cp -r triton/slow_intent model_repository/
cat triton/priority.pbtxt >> model_repository/slow_intent/config.pbtxt
docker run -d --name triton-prio -p 8000:8000 -v $PWD/model_repository:/models \
  nvcr.io/nvidia/tritonserver:${TRITON}-py3 tritonserver --model-repository=/models --strict-model-config=true
until curl -sf localhost:8000/v2/health/ready; do sleep 2; done
python tools/triton_priority.py --label NONE        # no priority: both tiers in one queue
python tools/triton_priority.py --label REJECT      # tier 1 first, tier 2 refused after 50 ms in the queue
sed -i 's/timeout_action: REJECT/timeout_action: DELAY/' model_repository/slow_intent/config.pbtxt
docker restart triton-prio; sleep 5; until curl -sf localhost:8000/v2/health/ready; do sleep 2; done
python tools/triton_priority.py --label DELAY       # tier 1 first, tier 2 waits instead
docker rm -f triton-prio
```

On the test machine (tier 1 alone: p99 about 20 ms):

| Policy | Tier 1 success | Tier 1 p99 | Tier 2 success |
|---|---|---|---|
| NONE | 87 % | 64 ms | 63 % |
| REJECT | 100 % | 25 ms | 39 % |
| DELAY | 100 % | 512 ms | 6 % |

Why does tier 1's p99 grow with DELAY, although it still goes first? Which policy would you choose, and what must
tier 2's clients do?

What did tier 1 pay for its protection? Where does the 50 ms queue timeout sit
in the Day 5 latency budget? What is the Ray Serve equivalent, and what is
missing from it (no priority levels, no queue-size policy per priority)?

## Evidence

`batching_sweep`, `overload`, `security_matrix` in `evidence/C05.2/`; on the GPU and cluster routes also
`triton_priority_none`, `triton_priority_reject`, `triton_priority_delay` and `security_matrix_envoy`.

```bash
make -C ../.. evidence-check LAB=C05.2
```

## Capstone thread (30 min, M4)

The gateway policy file is part of your capstone: commit `gateway/policy.yaml`
with your two tenants, and rotate `keys/` into an ExternalSecret on Day 10. The
capstone target "no static credentials" applies to the private key too.

## Troubleshooting

- Model Analyzer profiles only `config_default`: the first configuration (`max_batch_size: 1`) did not load. Read its `load failed` line; the `sed` line of Step 1 removes the two usual causes.
- Envoy answers 503 although the model server runs: its proxies live in `envoy-gateway-system`, which `model-server-netpol.yaml` must allow.
- Every request 401: clock skew between token issuer and gateway; tokens carry `iat`/`exp`.
- 502 from the gateway: the upstream URL in `policy.yaml` is wrong or the model server is not ready.
- `tools/overload.py` itself saturates the laptop: run it from another machine or reduce `--t2-concurrency`.
