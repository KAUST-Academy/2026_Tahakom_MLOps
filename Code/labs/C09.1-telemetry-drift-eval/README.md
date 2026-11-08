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

```bash
python tools/record_slis.py --owner "$ONCALL" --slo "99.5% of requests < 300 ms over 28 days" \
  --diagnosis "<one sentence>"
```

## Stage 2 - One request across the system (35 min)

```bash
(cd ../.. && MODEL_PATH=artifacts/candidates/baseline/model.onnx INJECT_LATENCY_MS=300 INJECT_LATENCY_FRACTION=0.2 \
   uvicorn mlopslab.serve:app --port 8080 > model.log 2>&1 &)
cd ../C05.2-secure-serving && GATEWAY_PUBLIC_KEY=keys/public.pem GATEWAY_POLICY=gateway/policy.yaml \
   uvicorn gateway.app:app --port 9000 > gateway.log 2>&1 & cd -
TOKEN=$(python ../C05.2-secure-serving/tools/issue_token.py token --tenant tenant-a --models icop-intent)
python tools/trace_demo.py --gateway http://localhost:9000 --token "$TOKEN"
python tools/correlate.py --trace-id "$SLOW_TRACE" --logs ../C05.2-secure-serving/gateway.log ../../model.log
python tools/correlate.py --trace-id "$PII_TRACE" --logs ../C05.2-secure-serving/gateway.log ../../model.log --record
```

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
python drift/drift_report.py --current replay_baseline         # control: nothing should fire
python drift/drift_report.py --current replay_shifted --record
```

Reference result: language mix PSI about 0.8 (alert) and token length PSI
about 0.19 (warn), while realized macro F1 drops by under two points and the
Arabic slice by about three. Response: investigate, not retrain. Alerting on a
p-value over an hour of traffic would have fired on the control as well: why
are effect sizes (PSI, JS) the right tool here?

LLM sample: score 20 sampled agent-assist replies with the C03.2 judge (same
pinned prompt version) and audit five by hand:
`python ../C03.2-candidate-evaluation/eval/judge.py --judge llm --out results/prod_judge.json`.
Record agreement; the judge is a trend signal, the human audit is the check.

## Evidence

`slis`, `correlated_trace`, `drift_report` in `evidence/C09.1/`.

```bash
make -C ../.. evidence-check LAB=C09.1
```

## Capstone thread (30 min, M5)

Commit the rules and dashboard JSON to the deploy repository. M5 needs an
injected drift that fires an alert routed to the team and to the CT webhook:
push `intent_drift_psi` with `--push-metrics` and add the alert in C09.2.
