#!/usr/bin/env bash
. "$(dirname "$0")/../lib.sh"
lab_begin C10.1 "Verified canary rollback" labs/C10.1-canary-rollback
require "the baseline model" "C03.1 step 4" '[ -f artifacts/candidates/baseline/model.onnx ]'
cleanup() { . "$TESTS/step.sh"; kubectl -n team-a-staging delete rollout intent; }

step L1 "Local: slow canary aborts" 200 <<'X'
python tools/canary_local.py --fault latency | tee l.log; expect RolloutAborted l.log
X
step L2 "Local: wrong canary, without and with the golden set" 400 <<'X'
python tools/canary_local.py --fault wrong | tee l.log; expect 'promoted to 100' l.log
python tools/canary_local.py --fault wrong --golden | tee l.log; expect RolloutAborted l.log
X
step 2 "Cluster: install, first stable version" 900 <<'X'
kubectl create ns team-a-staging --dry-run=client -o yaml | kubectl apply -f -
(cd ../..; bg mlflowpf kubectl -n mlops port-forward svc/mlflow 5000:5000; wait_http http://localhost:5000/health 60; MLFLOW_TRACKING_URI=http://localhost:5000 python scripts/seed_cluster_model.py --versions 2; stop mlflowpf)
ARCH=$(kubectl get nodes -o jsonpath='{.items[0].status.nodeInfo.architecture}')
sed "s#linux-amd64#linux-$ARCH#" rollouts/plugin-config.yaml | kubectl apply -f - && kubectl -n argo-rollouts rollout restart deploy/argo-rollouts
kubectl -n argo-rollouts rollout status deploy/argo-rollouts --timeout=200s
kubectl apply -f rollouts/gateway.yaml -f rollouts/podmonitor.yaml
sed -e "s#COURSE_IMAGE_DIGEST#$COURSE_IMAGE#g" -e "s#^  replicas: 4#  replicas: ${REPLICAS:-4}#" rollouts/rollout.yaml | kubectl apply -f - -f rollouts/services-route.yaml -f rollouts/analysis-template.yaml
kubectl argo rollouts status intent -n team-a-staging --timeout 400s
S=; for i in $(seq 1 30); do S=$(kubectl -n envoy-gateway-system get svc -o name -l gateway.envoyproxy.io/owning-gateway-name=inference); [ -n "$S" ] && break; sleep 5; done
bg gw kubectl -n envoy-gateway-system port-forward "$S" 8081:80; sleep 5
curl -s localhost:8081/v1/predict -H 'content-type: application/json' -d '{"texts":["I lost my card"]}' | jq -e .model_version
bg k6 k6 run -e URL=http://localhost:8081/v1/predict k6/canary.js
sleep 150      # Prometheus must see the pods before the first analysis
X
step 2b "Clean release: 10, 50, 100 %" 900 needs=2 <<'X'
tools/ship.sh 2; kubectl argo rollouts status intent -n team-a-staging --timeout 700s; kubectl argo rollouts get rollout intent -n team-a-staging
X
step 3 "Slow canary aborts" 900 needs=2 <<'X'
tools/ship.sh 2 200 0.2
P=; for i in $(seq 1 300); do P=$(kubectl -n team-a-staging get rollout intent -o jsonpath='{.status.abort}'); [ "$P" = true ] && break; sleep 2; done; [ "$P" = true ]; T=$(date +%s)
until [ "$(kubectl get httproute intent -n team-a-staging -o jsonpath='{.spec.rules[0].backendRefs[0].weight}')" = 100 ]; do sleep 1; done; S=$(( $(date +%s) - T ))
kubectl argo rollouts get rollout intent -n team-a-staging; fact "abort to stable 100 %: $S s"
python tools/record_cluster.py --rollback-seconds "$S"
X
step 4 "Wrong canary: promoted, then caught by the golden set" 2400 needs=2 <<'X'
R="kubectl argo rollouts"; N="-n team-a-staging"
tools/ship.sh 1; $R status intent $N --timeout 700s
tools/ship.sh 2 0 0 0.3; $R status intent $N --timeout 700s; fact "wrong release without the golden set: promoted"
$R undo intent $N; $R status intent $N --timeout 700s
sed "s#COURSE_IMAGE_DIGEST#$COURSE_IMAGE#" rollouts/analysis-template-quality.yaml | kubectl apply -f -
kubectl $N patch rollout intent --type=json -p '[{"op":"add","path":"/spec/strategy/canary/analysis/templates/-","value":{"templateName":"intent-canary-quality"}}]'
tools/ship.sh 2 0 0 0.3
P=; for i in $(seq 1 300); do P=$(kubectl $N get rollout intent -o jsonpath='{.status.abort}'); [ "$P" = true ] && break; sleep 2; done
$R get rollout intent $N; [ "$P" = true ]; fact "wrong release with the golden set: aborted"
X
step 6 "Privacy and governance gate" 300 <<'X'
make -C ../../capstone label-queue
python tools/governance_gate.py --approver vast-test --record | tee g.log || true
for c in ropa dsr tuple; do grep -iE "(PASS|ok).*\b$c\b|\b$c\b.*(PASS|ok)" g.log; done
T=../../capstone/deploy/platform/kafka-topics.yaml; cp $T /tmp/topics.bak; sed -i '0,/retention.ms: 604800000/s//retention.ms: 2592000000/' $T
must_fail "BLOCK" python tools/governance_gate.py --approver vast-test; cp /tmp/topics.bak $T
X
