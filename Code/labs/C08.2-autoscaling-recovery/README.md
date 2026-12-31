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
| CPU | `sim/autoscale_sim.py` (same policy shape: bounded, fast up, slow down, fallback; its `--safe` default is 10, the ScaledObject declares 6) | built into the simulator |

## Step 1 - Choose the signal and the bounds (20 min)

Read `keda/scaledobject-intent.yaml`. Answer in writing:
- why count each in-flight HTTP request once? The server gauge already includes requests waiting for a batch. Adding queue depth double counts work. Confirm the namespace contains only the target service.
- test the illustrative target of eight requests per replica with the C05.2 workload and latency objective.
- why `minReplicaCount: 2`? why `maxReplicaCount: 10`? (availability floor; cost and quota ceiling)
- why scale up in 30 s but down one pod per minute after 5 minutes?

The vLLM object scales on `vllm:num_requests_waiting`; the capstone consumer on Kafka lag.

## Step 2 - Demand and capacity trace (35 min, cluster)

Prerequisites: the staging release `team-a-intent-staging` in `team-a-staging` (C04.2 Step 6). Without Argo CD, from
`Code/`: `export COURSE_IMAGE=...@sha256:...; scripts/staging_release.sh` (it needs `icop-intent` v1 in the *cluster*
MLflow: `scripts/seed_cluster_model.py`, see C10.1 Step 2), and the Prometheus from Day 1. On a laptop-sized kind
cluster scale `kubeflow`, `kafka/strimzi-cluster-operator` and `argocd` to 0 first (and back at the end of the day):
six replicas of the model server plus the platform do not fit the Docker VM otherwise.
This lab changes the release with Helm (`helm upgrade`, `helm rollback`), and Argo CD would undo that within
seconds. If C04.2's Argo CD Application created it, hand it to Helm before you scale Argo CD to 0 (its controller does the delete):
`kubectl -n argocd delete applications.argoproj.io team-a-intent-staging` (Argo CD removes its objects), then
`scripts/staging_release.sh` from `Code/` (the same release, owned by Helm).

```bash
cd labs/C08.2-autoscaling-recovery
kubectl apply -f keda/scaledobject-intent.yaml
kubectl -n monitoring port-forward svc/kps-kube-prometheus-stack-prometheus 9090 & PROM_PID=$!; export PROM_URL=http://localhost:9090
python tools/trace_replicas.py --minutes 13 --out results/trace.csv & TRACE_PID=$!
# the load generator runs in a pod: a kubectl port-forward breaks at ~100 rps ("lost connection to pod")
kubectl -n team-a-staging run steploader --image "$COURSE_IMAGE" --restart=Never --command -- sh -c \
  "cd /course/labs/C08.2-autoscaling-recovery && python tools/step_load.py --url http://team-a-intent-staging-intent.team-a-staging \
   --steps 20:120 120:240 300:120 20:240 --out /tmp/load.csv && cat /tmp/load.csv"
kubectl -n team-a-staging wait pod/steploader --for=jsonpath='{.status.phase}'=Succeeded --timeout=20m
kubectl -n team-a-staging logs steploader | grep -E '^(sent |WARNING)'   # "sent N requests; non-200: 0 (0.0 % error rate)"
# kubectl cp needs a running container; a finished pod's log can still be read
mkdir -p results && kubectl -n team-a-staging logs steploader | sed -n '/^t_sched_s,/,$p' > results/load.csv
kubectl -n team-a-staging delete pod steploader
wait "$TRACE_PID"                                      # wait only for the trace
python tools/trace_replicas.py --record --out results/trace.csv --scaledobject keda/scaledobject-intent.yaml
kill "$PROM_PID"                                          # the Prometheus port-forward; watch `kubectl get hpa -w` meanwhile
```

The load takes about 12 minutes. On a kind cluster the server answers in 7-10 ms, so 300 rps is only about 3
requests in flight and the threshold of 8 per replica is never reached: the trace stays at 2 replicas. To see scaling,
slow the server first: `helm -n team-a-staging upgrade team-a-intent-staging ../C04.2-gpu-infrastructure-delivery/charts/intent-serving --reuse-values --set-json server.inject.latencyMs=80 --set-json server.inject.latencyFraction=1`
and watch `kubectl get hpa -w`: scaling starts when the TARGETS column passes 8 per replica. The load generator is a single
Python process and becomes CPU-bound well below 300 rps once requests take 80 ms, so if TARGETS stays low, use fewer, slower
requests (a higher `latencyMs`) rather than more rate. Undo the injection afterwards with the same command and `0`/`0`.
KEDA warns that `pollingInterval` and `cooldownPeriod` are "not relevant" with `minReplicaCount: 2`: they govern
scaling to and from zero (the fallback still engaged after about 30 s, three failed polls). Here the HPA's 15 s sync and
its `scaleUp`/`scaleDown` behaviour decide the pace.

Plot replicas, ready replicas and p95 over time (any tool). Find the gap
between `replicas` and `ready`: that is your pod startup time, and it is the
latency debt every scale-up pays. What would shorten it? (Smaller image, model
on a local cache, warm-up already in the readiness probe.)

## Step 3 - Take the metric away (25 min)

```bash
tools/break_metric.sh team-a-staging intent-model | tee break.log
python tools/record_missing.py --log break.log          # records missing_metric_cluster
```

The script restores the original query by itself, also if you interrupt it; if it was killed hard, `kubectl apply -f keda/scaledobject-intent.yaml` restores it.

After the failure threshold is exceeded, KEDA targets six replicas or the higher current count. Compare desired and ready counts. Verify that fallback clears after restoration. The HPA uses 300 seconds of stabilization and removes at most one replica per minute. The simulator uses arrivals per second, defaults to ten fallback replicas and waits another 300 seconds between removals.

## Step 4 - Compare policies before you choose one (20 min, every route)

```bash
python sim/autoscale_sim.py --compare --out results/sim.csv
open results/sim_compare.png          # macOS; elsewhere open the PNG with any viewer
```

Reference result: with the metric missing during a burst, `freeze` and
`missing_as_zero` both violate the latency objective for about 5 minutes and
drop requests; `fallback` to a declared peak count keeps the service inside
the objective for most of the outage at about 20 % more replica-minutes. That
cost is the price of being blind; write it into the capacity plan.

Change them with `--safe N` and `--startup-s N` and rerun. Which matters more for this burst? Expect both to
matter: with `--startup-s 120` (the default is 45) the fallback's violations grow from 77 s to 363 s, and with `--safe 6` (what the
ScaledObject declares, as the CPU cluster cannot hold 10 replicas) the fallback is as bad as `freeze`: 315 s and 6263
dropped requests. Why is a fallback of 6 not "safe" for this burst, and what would you declare?

## Evidence

`scaling_policy`, `demand_trace`, `missing_metric` in `evidence/C08.2/`
(`missing_metric` comes from the simulator, labelled `analyzed`; the live drill of Step 3 is recorded
separately as `missing_metric_cluster`).

## Capstone thread (30 min, M4)

M4 requires "KEDA scales the consumer on Kafka lag and the classifier on
in-flight requests, then back to baseline". Apply `keda/scaledobject-consumer.yaml`
to your consumer and keep the trace CSV as evidence.
