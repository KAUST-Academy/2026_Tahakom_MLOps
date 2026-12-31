#!/usr/bin/env bash
. "$(dirname "$0")/../lib.sh"
lab_begin C09.1 "Telemetry, drift and production evaluation" labs/C09.1-telemetry-drift-eval
require "the baseline model" "C03.1 step 4" '[ -f artifacts/candidates/baseline/model.onnx ]'
cleanup() { docker rm -f vllm-test; pkill -f mlopslab.serve:app; pkill -f gateway.app:app; }

step 1 "Recording rules and dashboard" 400 <<'X'
kubectl apply -f monitoring/recording-rules.yaml -f monitoring/dashboard-configmap.yaml
bg prom kubectl -n monitoring port-forward svc/kps-kube-prometheus-stack-prometheus 9090; wait_http http://localhost:9090/-/ready 60
for i in $(seq 1 30); do curl -s localhost:9090/api/v1/rules | has gpu.correlation && break; sleep 10; done
curl -s localhost:9090/api/v1/rules | jq -r '.data.groups[].rules[] | select((.name|startswith("intent:")) or (.name|startswith("gpu:"))) | "\(.name) \(.health) \(.lastError // "")"' | tee r.log
expect 'gpu:sm_active' r.log; ! grep -q ' err' r.log
for q in intent:batch_size:mean_5m gpu:sm_active:avg_by_pod gpu:fb_used_mib:by_namespace; do fact "$q: $(curl -s localhost:9090/api/v1/query --data-urlencode "query=$q" | jq '.data.result | length') series"; done
python tools/record_slis.py --owner team-a-ml-oncall --slo "99.5% of requests < 300 ms over 28 days" --diagnosis "automated run, no diagnosis"; stop prom
X
step 2 "One request across the system" 300 <<'X'
[ -f ../C05.2-secure-serving/keys/public.pem ] || (cd ../C05.2-secure-serving && python tools/issue_token.py keys)
pkill -f mlopslab.serve:app || true; pkill -f gateway.app:app || true; sleep 1
(cd ../.. && MODEL_PATH=artifacts/candidates/baseline/model.onnx INJECT_LATENCY_MS=300 INJECT_LATENCY_FRACTION=0.2 setsid nohup uvicorn mlopslab.serve:app --port 8080 > model.log 2>&1 < /dev/null & echo "m $!" >> "$LOGS/pids")
(cd ../C05.2-secure-serving && GATEWAY_PUBLIC_KEY=keys/public.pem GATEWAY_POLICY=gateway/policy.yaml setsid nohup uvicorn gateway.app:app --port 9000 > gateway.log 2>&1 < /dev/null & echo "g $!" >> "$LOGS/pids")
wait_http http://localhost:8080/readyz 60; wait_http http://localhost:9000/healthz 30
TOKEN=$(cd ../C05.2-secure-serving && python tools/issue_token.py token --tenant tenant-a --models icop-intent)
python tools/trace_demo.py --gateway http://localhost:9000 --token "$TOKEN" | tee trace_demo.out; unset TOKEN
eval "$(grep '^export' trace_demo.out)"
python tools/correlate.py --trace-id "$SLOW_TRACE" --logs ../C05.2-secure-serving/gateway.log ../../model.log
python tools/correlate.py --trace-id "$PII_TRACE" --logs ../C05.2-secure-serving/gateway.log ../../model.log --record
X
step 3 "Drift against realized quality" 200 <<'X'
python drift/drift_report.py --current replay_baseline
python drift/drift_report.py --current replay_shifted --record | tee d.log; fact "$(tail -1 d.log)"
X
step 3b "Judge drift with vLLM" 1200 <<'X'
vllm_up qwen3-0.6b Qwen/Qwen3-0.6B --max-model-len=8192
JUDGE_BASE_URL=http://localhost:8000/v1 JUDGE_MODEL=Qwen/Qwen3-0.6B \
python ../C03.2-candidate-evaluation/eval/judge.py --judge llm --out results/prod_judge.json --evidence-lab C09.1 --evidence-name prod_judge; vllm_down
X
