#!/usr/bin/env bash
. "$(dirname "$0")/../lib.sh"
lab_begin C08.2 "Autoscaling and failure recovery" labs/C08.2-autoscaling-recovery
cleanup() { . "$TESTS/step.sh"; kubectl -n team-a-staging delete scaledobject intent-model; kubectl -n team-a-staging delete pod steploader --ignore-not-found; }

step 4 "Simulator: three policies" 300 <<'X'
python sim/autoscale_sim.py --compare --out results/sim.csv
X
require "the staging release" "C04.2 step 6d" 'kubectl -n team-a-staging get deploy team-a-intent-staging-intent'

step 2 "Load steps and the replica trace" 1500 <<'X'
kubectl apply -f keda/scaledobject-intent.yaml; mkdir -p results; kubectl -n team-a-staging delete pod steploader --ignore-not-found
bg prom kubectl -n monitoring port-forward svc/kps-kube-prometheus-stack-prometheus 9090; export PROM_URL=http://localhost:9090; wait_http $PROM_URL/-/ready 60
python tools/trace_replicas.py --minutes 13 --out results/trace.csv & T=$!
kubectl -n team-a-staging run steploader --image "$COURSE_IMAGE" --restart=Never --command -- sh -c \
  "cd /course/labs/C08.2-autoscaling-recovery && python tools/step_load.py --url http://team-a-intent-staging-intent.team-a-staging \
   --steps 20:120 120:240 300:120 20:240 --out /tmp/load.csv && cat /tmp/load.csv"
wait_pod team-a-staging steploader 1200
kubectl -n team-a-staging logs steploader | grep -E '^(sent |WARNING)' | tee l.log; fact "$(head -1 l.log)"
wait $T; python tools/trace_replicas.py --record --out results/trace.csv --scaledobject keda/scaledobject-intent.yaml
fact "most replicas seen: $(cut -d, -f2 results/trace.csv | sort -n | tail -1)"; kubectl -n team-a-staging delete pod steploader
X
step 2b "Slow the server, so it scales" 900 needs=2 <<'X'
C=../C04.2-gpu-infrastructure-delivery/charts/intent-serving; R=team-a-intent-staging
helm -n team-a-staging upgrade $R $C --reuse-values --set-json server.inject.latencyMs=400 --set-json server.inject.latencyFraction=1 --wait
kubectl -n team-a-staging run steploader --image "$COURSE_IMAGE" --restart=Never --command -- sh -c "cd /course/labs/C08.2-autoscaling-recovery && python tools/step_load.py --url http://$R-intent.team-a-staging --steps 100:240 --out /tmp/l.csv"
MAX=0; for i in $(seq 1 28); do N=$(kubectl -n team-a-staging get deploy $R-intent -o jsonpath='{.spec.replicas}'); [ "$N" -gt $MAX ] && MAX=$N; sleep 10; done
kubectl -n team-a-staging get hpa; kubectl -n team-a-staging delete pod steploader
helm -n team-a-staging upgrade $R $C --reuse-values --set-json server.inject.latencyMs=0 --set-json server.inject.latencyFraction=0 --wait
fact "with 400 ms injected latency it scaled to $MAX replicas"; [ $MAX -gt 2 ]
X
step 3 "Take the metric away" 500 needs=2 <<'X'
tools/break_metric.sh team-a-staging intent-model | tee break.log
python tools/record_missing.py --log break.log | tee m.log; expect 'engaged: True' m.log
X
