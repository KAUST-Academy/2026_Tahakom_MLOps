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

## Step 1 - Batching under a latency objective (30 min)

```bash
cd labs/C05.2-secure-serving
python tools/batching_sweep.py --slo-ms 50 --concurrency 16                 # CPU route
# GPU route (tritonserver:<TRITON>-py3-sdk image, repository from C05.1 built with --device gpu):
model-analyzer profile -f triton/ma.yaml && model-analyzer report -f triton/ma.yaml
```

Record the top three configurations (throughput, p99, memory). Why does a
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

Read `gateway/app.py` top to bottom. For each row of the matrix, name the line
that refuses it. Then read `gateway.log`: the PII request is logged as
`pii_kinds: ["national_id", "phone"]` with no values, and the tenant comes from
the token even when the client forged `x-tenant-id`.

Cluster route: apply `envoy-gateway/*.yaml`, serve `keys/jwks.json` from a
ConfigMap behind the `jwks` Service, and rerun the matrix against the Envoy
Gateway address with `--direct http://team-a-intent-staging-intent.team-a-staging`
from a pod in `team-b`: the direct call must be blocked by NetworkPolicy.

## Step 3 - Overload, shedding and recovery (30 min)

```bash
python tools/overload.py --gateway http://localhost:9000 --seconds 20 --t2-concurrency 120 --t1-concurrency 4
```

Expected: tier 2 receives `503` with `Retry-After` once in-flight requests pass
`max_inflight - reserved_for_tier1`; tier 1 keeps a 100 % success rate; an
allowed request succeeds right after the burst.

Now look at tier 1's p99. Admission protected its *success rate*, not its
*latency*: tier-1 requests still queue behind tier-2 requests already inside the
model server. Latency protection needs priority inside the server. GPU route:
apply `triton/priority.pbtxt`, send tier 1 with priority 1, compare `REJECT`
with `DELAY` for priority 2, and record both tier-1 p99 values.

What did tier 1 pay for its protection? Where does the 50 ms queue timeout sit
in the Day 5 latency budget? What is the Ray Serve equivalent, and what is
missing from it (no priority levels, no queue-size policy per priority)?

## Evidence

`batching_sweep`, `overload`, `security_matrix` in `evidence/C05.2/`.

```bash
make -C ../.. evidence-check LAB=C05.2
```

## Capstone thread (30 min, M4)

The gateway policy file is part of your capstone: commit `gateway/policy.yaml`
with your two tenants, and rotate `keys/` into an ExternalSecret on Day 10. The
capstone target "no static credentials" applies to the private key too.

## Troubleshooting

- Every request 401: clock skew between token issuer and gateway; tokens carry `iat`/`exp`.
- 502 from the gateway: the upstream URL in `policy.yaml` is wrong or the model server is not ready.
- `tools/overload.py` itself saturates the laptop: run it from another machine or reduce `--t2-concurrency`.
