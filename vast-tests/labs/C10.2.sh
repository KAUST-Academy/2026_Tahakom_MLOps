#!/usr/bin/env bash
# SOAK_MIN=30 is the capstone's target; the default here is the same.
. "$(dirname "$0")/../lib.sh"
lab_begin C10.2 "Capstone readiness" capstone
require "the baseline model" "C03.1 step 4" '[ -f artifacts/candidates/baseline/model.onnx ]'
cleanup() { docker rm -f vllm-test kafka-test; pkill -f capstone.services; pkill -f mlopslab.serve:app; pkill -f mlopslab.mock_llm; }

step 1 "Corpus, features and parity" 900 <<'X'
make corpus; [ -x ../.venv-feast/bin/python ] || make -C .. venv-feast PY="$(uv python find 3.12)"
make features PY=$CODE/.venv-feast/bin/python
X
step 2 "Pipeline, train, evaluate" 900 <<'X'
cp -r ../artifacts/candidates /tmp/candidates.bak; make pipeline train evaluate || E=1
rm -rf ../artifacts/candidates; cp -r /tmp/candidates.bak ../artifacts/candidates; [ -z "${E:-}" ]
X
step 3 "RAG gate with the mock" 300 <<'X'
bg mock uvicorn mlopslab.mock_llm:app --port 8010; wait_http http://localhost:8010/v1/models 30
(cd .. && LLM_URL=http://localhost:8010/v1 bg assist uvicorn capstone.services.assist:app --port 8200); wait_http http://localhost:8200/docs 60
make rag-eval MOCK=1; stop assist
X
step 4 "RAG gate with vLLM" 1500 known="a 0.6B model may miss the Arabic thresholds" <<'X'
vllm_up qwen3-0.6b Qwen/Qwen3-0.6B --max-model-len=8192
(cd .. && LLM_URL=http://localhost:8000/v1 bg assist2 uvicorn capstone.services.assist:app --port 8200); wait_http http://localhost:8200/docs 60
make rag-eval | tee r.log; vllm_down
X
step 5 "Event path through Kafka" 500 <<'X'
kafka_up; for t in support.requests:6 support.predictions:6 support.dlq:1; do docker exec kafka-test /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --create --if-not-exists --topic ${t%:*} --partitions ${t#*:}; done
(cd .. && MODEL_PATH=artifacts/candidates/baseline/model.onnx bg serve uvicorn mlopslab.serve:app --port 8080); wait_http http://localhost:8080/readyz 60
export KAFKA_BOOTSTRAP=localhost:9092; (cd .. && MODEL_URL=http://localhost:8080 bg consumer python -m capstone.services.stream consume); sleep 5
make replay; sleep 10
n() { docker exec kafka-test /opt/kafka/bin/kafka-get-offsets.sh --bootstrap-server localhost:9092 --topic $1 | awk -F: '{s+=$3} END {print s+0}'; }
fact "events in $(n support.requests), scored $(n support.predictions), DLQ $(n support.dlq)"; [ "$(n support.predictions)" -gt 0 ]; stop consumer
X
step 6 "Soak at 50 requests/s" 2700 <<'X'
curl -sf localhost:8080/readyz > /dev/null || { (cd .. && MODEL_PATH=artifacts/candidates/baseline/model.onnx bg serve uvicorn mlopslab.serve:app --port 8080); wait_http http://localhost:8080/readyz 60; }
python tools/soak_report.py --url http://localhost:8080 --rps 50 --minutes ${SOAK_MIN:-30} --disruption none --record | tail -20
X
step 7 "Label queue, drift, governance, index" 300 <<'X'
make label-queue drift governance evidence; expect 'Rubric coverage' EVIDENCE.md
X
manual 8 "Demonstration and defence" "done by the team"
