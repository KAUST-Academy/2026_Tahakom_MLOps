# Lab C09.1 - Telemetry, Drift and Production Evaluation

**Day 9 - AI Observability and Production Reliability - 120 min + 30 min capstone thread**

Three stages, one question: is the service up, fast, right and cheap, and can
you prove which release produced a given answer? You turn metrics into SLIs
with recording rules and a dashboard-as-code, follow one request across the
gateway and the model server by trace id without exposing its content, then
replay a shifted population and compare input drift with realized quality.

| Route | Metrics and traces | Drift |
|---|---|---|
| Cluster | kube-prometheus-stack, the chart's ServiceMonitor, OTel Collector to Tempo | `drift/drift_report.py --push-metrics` to a Pushgateway |
| CPU | local processes, JSON logs, spans in files | same script, offline |

**Prerequisites** (from earlier labs; one-line fallbacks, run from `Code/`):

- C03.1 Step 4, the model: `artifacts/candidates/baseline/model.onnx`. Fallback:
  `python labs/C03.1-training-hpo-recovery/train/hpo.py search --study c031 --trials 2 --worker 1 && python labs/C03.1-training-hpo-recovery/train/hpo.py export --study c031`
- C05.2 Step 1, the gateway keys: `labs/C05.2-secure-serving/keys/`. Fallback:
  `(cd labs/C05.2-secure-serving && python tools/issue_token.py keys)`

The on-call team name is used below; use the one in `drift/thresholds.yaml`:

```bash
export ONCALL=team-a-ml-oncall
```

## Stage 1 - SLIs and the GPU correlation (35 min)

```bash
cd labs/C09.1-telemetry-drift-eval
kubectl apply -f monitoring/recording-rules.yaml -f monitoring/dashboard-configmap.yaml
# Grafana -> "ICOP intent service: is it up, fast, right, cheap"
```

Read every rule in `monitoring/recording-rules.yaml`. Why is p95 computed from
`sum by (le)` of the buckets and never by averaging per-pod p95s? Why are
there no request id or tenant labels? Drive baseline then burst traffic
(`../C08.2-autoscaling-recovery/tools/step_load.py`) and put latency and queue
next to the GPU SM activity from Day 1. Diagnose: service, GPU or dependency?

CPU route (no cluster): `kubectl apply` and Grafana are not available. Read the rules and
`monitoring/dashboard-intent.json`, write your diagnosis from what the rules would show, and say in it that
the dashboard was not run; do not record a diagnosis as if you had seen the panels.

```bash
python tools/record_slis.py --owner "$ONCALL" --slo "99.5% of requests < 300 ms over 28 days" \
  --diagnosis "<one sentence>"
```

## Stage 2 - One request across the system (35 min)

```bash
(cd ../.. && MODEL_PATH=artifacts/candidates/baseline/model.onnx INJECT_LATENCY_MS=300 INJECT_LATENCY_FRACTION=0.2 \
   uvicorn mlopslab.serve:app --port 8080 > model.log 2>&1 &)
(cd ../C05.2-secure-serving && GATEWAY_PUBLIC_KEY=keys/public.pem GATEWAY_POLICY=gateway/policy.yaml \
   uvicorn gateway.app:app --port 9000 > gateway.log 2>&1 &)
TOKEN=$(python ../C05.2-secure-serving/tools/issue_token.py token --tenant tenant-a --models icop-intent)
python tools/trace_demo.py --gateway http://localhost:9000 --token "$TOKEN" | tee trace_demo.out
eval "$(grep '^export' trace_demo.out)"      # sets SLOW_TRACE and PII_TRACE
python tools/correlate.py --trace-id "$SLOW_TRACE" --logs ../C05.2-secure-serving/gateway.log ../../model.log
python tools/correlate.py --trace-id "$PII_TRACE" --logs ../C05.2-secure-serving/gateway.log ../../model.log --record
```

When done: `pkill -f "mlopslab.serve:app"; pkill -f "gateway.app:app"`. Ports 8080 and 9000 are often
taken (check with `lsof -i :8080`). `model.log` is written at the repo root and `gateway.log` in C05.2;
neither is evidence.

The `traceparent` header carries one trace id from the gateway into the model
server's span and logs. For the slow request, which tier owns the 300 ms? For
the PII request: both tiers recorded *that* a national id and a phone number
were present (`pii_kinds`), neither recorded the values. Cluster route: set
`OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector.observability:4318` on both
and find the same trace in Tempo; the collector's `attributes/redact`
processor is the second line of defence.

## Stage 3 - Drift versus realized quality (40 min)

```bash
cat drift/thresholds.yaml
python drift/drift_report.py --current replay_baseline         # control: nothing should fire (PSI exactly 0)
python drift/drift_report.py --current replay_shifted --record
```

Reference result: language mix PSI about 0.8 (alert) and token length PSI
about 0.19 (warn), while realized macro F1 drops by under two points and the
Arabic slice by about three. Response: investigate, not retrain. The control replays the
reference against itself, so it only proves the plumbing. Why are effect sizes
(PSI, JS) the right tool here, when a p-value over an hour of traffic is
"significant" for any tiny shift at large n?

LLM judge drift check: re-run the C03.2 judge (same pinned prompt version) on its 20 fixed
pairs and compare its agreement with the Day 3 record; audit five by hand. It records under
C09.1 (`prod_judge`) and leaves C03.2's `judge_agreement` untouched:

```bash
JUDGE_BASE_URL=http://localhost:8000/v1 JUDGE_MODEL=Qwen/Qwen3-0.6B \
python ../C03.2-candidate-evaluation/eval/judge.py --judge llm --out results/prod_judge.json \
  --evidence-lab C09.1 --evidence-name prod_judge
```

CPU route without an LLM: add `--judge heuristic` instead of `--judge llm` (and drop the two
variables): it exercises the mechanics only and is recorded as `rehearsal`. The judge is a trend signal,
the human audit is the check.

## Evidence

`slis`, `correlated_trace`, `drift_report` in `evidence/C09.1/`.

```bash
make -C ../.. evidence-check LAB=C09.1
```

## Capstone thread (30 min, M5)

Commit the rules and dashboard JSON to the deploy repository. M5 needs an
injected drift that fires an alert routed to the team and to the CT webhook:
push `intent_drift_psi` with `--push-metrics` and add the alert in C09.2.
