#!/usr/bin/env bash
. "$(dirname "$0")/../lib.sh"
lab_begin C02.1 "Reproducible pipeline" labs/C02.1-reproducible-pipeline
require "the Python environment" "setup.sh step 5" '[ -x .venv/bin/python ] && [ -f data/fixtures/train.parquet ]'
cleanup() { . "$TESTS/step.sh"; docker compose -f orchestrators/airflow/docker-compose.yaml down; docker rm -f kafka-test; kubectl -n kafka delete pod stream; kubectl delete -f streaming/topic.yaml; kubectl delete -f streaming/kafka-cluster.yaml; }

step 1 "Local run with one injected failure" 300 <<'X'
rm -rf ../../data/work/c021
FAIL_ONCE=transform python pipeline/run_local.py
python pipeline/run_local.py
X
step 2 "Repeat: identical digests" 300 <<'X'
python pipeline/run_local.py --repeat | tee r.log; expect IDENTICAL r.log
X
step 3 "Kubeflow Pipelines" 2400 <<'X'
kubectl -n kubeflow wait --for=condition=Available deploy --all --timeout=900s
kubectl apply -f orchestrators/kfp/work-pvc.yaml
python orchestrators/kfp/pipeline.py --compile intent_pipeline.yaml
grep -n "maxRetryCount\|image:" intent_pipeline.yaml | head
bg kfp kubectl -n kubeflow port-forward svc/ml-pipeline-ui 8888:80
wait_http http://localhost:8888 60
python orchestrators/kfp/pipeline.py --submit --host http://localhost:8888 --fail-once transform | tee k.log
export KFP_RUN_ID=$(sed -n 's/^run id: //p' k.log)
python - <<'P'
import os, time, kfp
c = kfp.Client(host="http://localhost:8888"); t = time.time()
while time.time() - t < 1300:
    s = str(c.get_run(os.environ["KFP_RUN_ID"]).state)
    if s.split(".")[-1].upper() in ("SUCCEEDED", "FAILED", "CANCELED"): break
    time.sleep(10)
print("KFP run state:", s); raise SystemExit("SUCCEEDED" not in s.upper())
P
kubectl -n kubeflow get pods | grep c021 || true
python pipeline/record_orchestrator.py --engine kfp --artifact intent_pipeline.yaml \
  --trigger manual --run-id "$KFP_RUN_ID" --retry-observed transform --config-lines 120
stop kfp
X
step 3b "Airflow" 2400 <<'X'
D="docker compose -f orchestrators/airflow/docker-compose.yaml"
$D down -v || true; $D build || $D build      # again if PyPI does not answer
$D up -d
for i in $(seq 1 60); do $D exec -T airflow airflow dags list 2> /dev/null | has c021_intent_pipeline && break; sleep 5; done
$D exec -T airflow airflow dags trigger c021_intent_pipeline --run-id c021-retry --conf '{"fail_once": "transform"}'
for i in $(seq 1 60); do $D exec -T airflow airflow tasks states-for-dag-run c021_intent_pipeline c021-retry 2> /dev/null > a.log || true
  [ "$(grep -c success a.log)" -ge 4 ] && break; grep -qw failed a.log && break; sleep 10; done
cat a.log; [ "$(grep -c success a.log)" -ge 4 ]
python pipeline/record_orchestrator.py --engine airflow --artifact orchestrators/airflow/intent_pipeline_dag.py \
  --trigger manual --run-id c021-retry --retry-observed transform --config-lines 70
X
step 4 "Stream landing through a crash" 300 <<'X'
python streaming/ingest.py reset
python streaming/ingest.py produce
python streaming/ingest.py consume --crash-after 3 || true
python streaming/ingest.py consume
python streaming/ingest.py verify --record | tee v.log; expect PASS v.log
B="--root ../../data/work/c021-bad"
python streaming/ingest.py reset $B; python streaming/ingest.py produce $B
python streaming/ingest.py consume $B --commit-before-write --crash-after 3 || true
python streaming/ingest.py consume $B --commit-before-write
must_fail "FAIL|lost" python streaming/ingest.py verify $B
X
step 4b "The same through Kafka" 600 <<'X'
kafka_up; R="--root ../../data/work/c021-kafka"; K="--bootstrap localhost:9092"
docker exec kafka-test /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --create --if-not-exists --topic support.raw --partitions 1
python streaming/ingest.py reset $R; python streaming/ingest.py produce $R $K
python streaming/ingest.py consume $R $K --crash-after 3 || true
python streaming/ingest.py consume $R $K
python streaming/ingest.py verify $R | tee v.log; expect PASS v.log
X
step 4c "The same on the cluster, as in the README" 1500 <<'X'
kubectl -n kafka delete pod stream --ignore-not-found; kubectl apply -f streaming/kafka-cluster.yaml
kubectl -n kafka wait kafka/course-kafka --for=condition=Ready --timeout=10m || { kubectl -n kafka get pods; kubectl -n kafka describe kafka course-kafka | tail -20; exit 1; }
kubectl apply -f streaming/topic.yaml; kubectl -n kafka wait kafkatopic/support.raw --for=condition=Ready --timeout=60s
kubectl -n kafka run stream --image=$COURSE_IMAGE --env=KAFKA_BOOTSTRAP=course-kafka-kafka-bootstrap.kafka:9092 --command -- sleep 7200
kubectl -n kafka wait pod/stream --for=condition=Ready --timeout=5m
in_pod() { kubectl -n kafka exec stream -- sh -c "cd labs/C02.1-reproducible-pipeline && python streaming/ingest.py $*"; }
in_pod reset; in_pod produce; in_pod consume --crash-after 3 || true
in_pod consume; in_pod verify --record | tee v.log; expect PASS v.log
kubectl -n kafka cp stream:evidence/C02.1/stream_ingest.json ../../evidence/C02.1/stream_ingest.json
jq -e '.. | .bus? | select(. == "kafka")' ../../evidence/C02.1/stream_ingest.json
X
step 5 "Feast parity" 900 <<'X'
cd ../..; [ -x .venv-feast/bin/python ] || make venv-feast PY="$(uv python find 3.12)"
.venv-feast/bin/python capstone/features/make_customer_features.py
.venv-feast/bin/python capstone/features/parity_test.py --record
must_fail "FAIL|mismatch" .venv-feast/bin/python capstone/features/parity_test.py --materialize-lag-days 1
X
manual 6 "Comparison table" "reading and discussion"
