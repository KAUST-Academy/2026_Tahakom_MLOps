# Lab C08.2 - Autoscaling and Failure Recovery

**Day 8 - Scalable AI Systems - 120 min + 30 min capstone thread**

You autoscale the model service on a serving signal (concurrency or queue, not
CPU), within a floor and a ceiling you can defend, drive it with an open-loop
step load and trace replicas against latency, then take the scaling metric away
and check that the system does the *declared* safe thing. A simulator lets you
compare three missing-metric behaviours before you trust one in production.

| Route | Autoscaler | Load |
|---|---|---|
| Cluster | KEDA ScaledObjects (`keda/`), Prometheus from Day 1 | `tools/step_load.py` against the C04.2 release |
| CPU | `sim/autoscale_sim.py` (same policy: bounded, fast up, slow down, fallback) | built into the simulator |

## Step 1 - Choose the signal and the bounds (20 min)

Read `keda/scaledobject-intent.yaml`. Answer in writing:
- why in-flight + queued texts per replica, not CPU? (CPU saturates late and lies under batching; queueing is what users feel)
- where does the threshold `8` come from? (the C05.2 knee: concurrency per replica that still met the p99 objective)
- why `minReplicaCount: 2`? why `maxReplicaCount: 10`? (availability floor; cost and quota ceiling)
- why scale up in 30 s but down one pod per minute after 5 minutes?

The vLLM object scales on `vllm:num_requests_waiting`; the capstone consumer on Kafka lag.

## Step 2 - Demand and capacity trace (35 min, cluster)

```bash
cd labs/C08.2-autoscaling-recovery
kubectl apply -f keda/scaledobject-intent.yaml
kubectl -n monitoring port-forward svc/kps-kube-prometheus-stack-prometheus 9090 & export PROM_URL=http://localhost:9090
kubectl -n team-a-staging port-forward svc/team-a-intent-staging-intent 8080:80 &
python tools/trace_replicas.py --minutes 13 --out results/trace.csv &
python tools/step_load.py --url http://localhost:8080 --steps 20:120 120:240 300:120 20:240 --out results/load.csv
python tools/trace_replicas.py --record --out results/trace.csv --scaledobject keda/scaledobject-intent.yaml
```

Plot replicas, ready replicas and p95 over time (any tool). Find the gap
between `replicas` and `ready`: that is your pod startup time, and it is the
latency debt every scale-up pays. What would shorten it? (Smaller image, model
on a local cache, warm-up already in the readiness probe.)

## Step 3 - Take the metric away (25 min)

```bash
tools/break_metric.sh team-a-staging intent-model | tee break.log
python tools/record_missing.py --log break.log
```

Expected: after three failed polls the `Fallback` condition turns `True` and
the Deployment holds at least 6 replicas (`currentReplicasIfHigher`); after the
restore, fallback clears and normal scaling resumes.

## Step 4 - Compare policies before you choose one (20 min, every route)

```bash
python sim/autoscale_sim.py --compare --out results/sim.csv
open results/sim_compare.png
```

Reference result: with the metric missing during a burst, `freeze` and
`missing_as_zero` both violate the latency objective for about 5 minutes and
drop requests; `fallback` to a declared peak count keeps the service inside
the objective for most of the outage at about 20 % more replica-minutes. That
cost is the price of being blind; write it into the capacity plan.

Change `safe` and `startup_s` in the simulator and rerun. Which matters more
for this burst?

## Evidence

`scaling_policy`, `demand_trace`, `missing_metric` in `evidence/C08.2/`
(CPU route: `missing_metric` from the simulator, labelled `analyzed`).

## Capstone thread (30 min, M4)

M4 requires "KEDA scales the consumer on Kafka lag and the classifier on
request rate, then back to baseline". Apply `keda/scaledobject-consumer.yaml`
to your consumer and keep the trace CSV as evidence.
