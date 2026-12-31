#!/usr/bin/env bash
. "$(dirname "$0")/../lib.sh"
lab_begin X2 "Arabic language models" labs/X2-arabic-llm
require "the Python environment" "setup.sh step 5" '[ -x .venv/bin/python ]'
cleanup() { . "$TESTS/step.sh"; vllm_down; pkill -f capstone.services.assist; pkill -f mlopslab.mock_llm; kubectl -n team-a delete deploy vllm-allam --ignore-not-found; kubectl apply -f ../C01.1-gpu-container-isolation/manifests/10-quota.yaml; }

step 1 "Tokens per word, tokenizers trained here" 300 <<'X'
python fertility.py
X
step 1b "Tokens per word, Qwen3 and ALLaM" 300 <<'X'
pip install -q transformers sentencepiece; python fertility.py --hf $CODE/assets/qwen3-0.6b $CODE/assets/allam-7b | tee f.log; tail -4 f.log >> "$LOGS/facts"
X
step 2 "How customers write" 300 <<'X'
python arabic_robustness.py; python arabic_robustness.py --raw; BM25_ANALYZER=plain python arabic_robustness.py
python ../../capstone/eval/rag_eval.py --retrieval-only --out results/rag_light.json || true
BM25_ANALYZER=plain python ../../capstone/eval/rag_eval.py --retrieval-only --out results/rag_plain.json || true; ls results
X
step 3 "Arabic replies, mock LLM" 300 <<'X'
bg mock uvicorn mlopslab.mock_llm:app --port 8010; wait_http http://localhost:8010/v1/models 30
(cd ../.. && LLM_URL=http://localhost:8010/v1 bg assist uvicorn capstone.services.assist:app --port 8200); wait_http http://localhost:8200/docs 60
(cd ../.. && LLM_URL=http://localhost:8010/v1 python labs/X2-arabic-llm/arabic_llm_eval.py --adapters Qwen/Qwen3-0.6B tone-arabic); stop assist
X
step 3b "Arabic replies, Qwen3-0.6B" 1500 <<'X'
vllm_up qwen3-0.6b Qwen/Qwen3-0.6B --max-model-len=8192
(cd ../.. && LLM_URL=http://localhost:8000/v1 bg assist2 uvicorn capstone.services.assist:app --port 8200); wait_http http://localhost:8200/docs 60
(cd ../.. && LLM_URL=http://localhost:8000/v1 python labs/X2-arabic-llm/arabic_llm_eval.py --adapters Qwen/Qwen3-0.6B) | tee q.log; tail -1 q.log | sed 's/^/- /' >> "$LOGS/facts"; stop assist2; vllm_down
X
step 3c "Arabic replies, ALLaM-7B in FP8 on one 4090" 2400 <<'X'
[ -f $CODE/assets/allam-7b/config.json ] || { echo "error: ALLaM-7B is not downloaded (setup.sh step 13)"; exit 1; }
vllm_up allam-7b ALLaM-7B --max-model-len=4096 --quantization=fp8 --kv-cache-dtype=fp8 --gpu-memory-utilization=0.90 --enable-prefix-caching
fact "ALLaM-7B FP8: $(nvidia-smi -i 0 --query-gpu=memory.used --format=csv,noheader) used; $(docker logs vllm-test 2>&1 | grep -oiE 'GPU KV cache size: [0-9,]+ tokens' | tail -1)"
(cd ../.. && LLM_URL=http://localhost:8000/v1 LLM_MODEL=ALLaM-7B bg assist3 uvicorn capstone.services.assist:app --port 8200); wait_http http://localhost:8200/docs 60
(cd ../.. && LLM_URL=http://localhost:8000/v1 python labs/X2-arabic-llm/arabic_llm_eval.py --adapters ALLaM-7B) | tee a.log; tail -1 a.log | sed 's/^/- /' >> "$LOGS/facts"; stop assist3; vllm_down
X
step 3d "ALLaM manifest, as in the README" 200 known="no securityContext, asks 24Gi with a quota of 16Gi, volume not in the repo" <<'X'
kubectl apply -f "$TESTS/k8s/assets.yaml"; sed "s#VLLM_IMAGE_DIGEST#$VLLM_IMAGE#" manifests/vllm-allam-l4.yaml | kubectl apply -f -
kubectl -n team-a rollout status deploy/vllm-allam --timeout=100s || { kubectl -n team-a get rs -l app=vllm-allam -o json | jq -r '.items[].status.conditions[]?.message'; exit 1; }
X
manual 4 "Write the Arabic gate" "a decision"
