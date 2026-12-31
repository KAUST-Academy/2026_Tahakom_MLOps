#!/usr/bin/env bash
. "$(dirname "$0")/../lib.sh"
lab_begin C07.1 "Distributed LLM serving" labs/C07.1-llm-serving
cleanup() { . "$TESTS/step.sh"; vllm_down; kubectl -n team-a delete deploy vllm-qwen3 --ignore-not-found; kubectl apply -f ../C01.1-gpu-container-isolation/manifests/10-quota.yaml; }

step 1 "Layout from arithmetic" 60 <<'X'
python plan/placement.py
python plan/placement.py --models qwen3-0.6b allam-7b --hardware l4x1 l4x4 --max-model-len 4096
python plan/placement.py --record > /dev/null
X
require "Qwen3-0.6B" "setup.sh step 12" '[ -f assets/qwen3-0.6b/config.json ]'
require "the vLLM image" "setup.sh step 11" '[ -n "$VLLM_IMAGE" ]'

step 4a "Three LoRA adapters" 900 <<'X'
pip install -q transformers peft gguf
python lora/make_adapters.py --base $CODE/assets/qwen3-0.6b --out $CODE/adapters --mode random; chmod -R a+rX $CODE/adapters; ls $CODE/adapters
X
step 2a "The manifest, as in the README" 200 known="no securityContext, team-a is restricted; the volumes are not in the repo; the adapters come only in Step 4" <<'X'
kubectl apply -f "$TESTS/k8s/assets.yaml"; kubectl -n team-a delete deploy vllm-qwen3 --ignore-not-found
sed "s#VLLM_IMAGE_DIGEST#$VLLM_IMAGE#" manifests/vllm-l4.yaml | kubectl apply -f -
kubectl -n team-a rollout status deploy/vllm-qwen3 --timeout=100s || { kubectl -n team-a get rs -l app=vllm-qwen3 -o json | jq -r '.items[].status.conditions[]?.message'; exit 1; }
X
step 2b "The manifest with a securityContext" 1500 needs=4a <<'X'
kubectl apply -f "$TESTS/k8s/assets.yaml"; kubectl -n team-a delete deploy vllm-qwen3 --ignore-not-found; kubectl -n team-a delete job --all; kubectl -n team-a delete pod --all
sed "s#VLLM_IMAGE_DIGEST#$VLLM_IMAGE#" manifests/vllm-l4.yaml | yq '(select(.kind == "Deployment") | .spec.template.spec) |= (
  .securityContext = {"runAsNonRoot": true, "runAsUser": 10001, "fsGroup": 10001, "seccompProfile": {"type": "RuntimeDefault"}} |
  .containers[0].securityContext = {"allowPrivilegeEscalation": false, "capabilities": {"drop": ["ALL"]}} |
  .containers[0].env += [{"name": "HOME", "value": "/tmp"}])' > vllm-fixed.yaml
kubectl apply -f vllm-fixed.yaml; kubectl -n team-a rollout status deploy/vllm-qwen3 --timeout=1300s || { kubectl -n team-a logs deploy/vllm-qwen3 --tail=60; exit 1; }
bg vllmpf kubectl -n team-a port-forward svc/vllm-qwen3 8001:8000; wait_http http://localhost:8001/health 60
python bench/bench_llm.py --url http://localhost:8001/v1 --scenario shared --requests 20 --out results/k8s.json | tail -20; jq -e '.summary.ok == 20' results/k8s.json; stop vllmpf
X
step 3k "TP2 and DP2 in the cluster" 3000 needs=2b known="DP2 asks 8 CPU and 32Gi, team-a's quota is 4 and 16Gi (raised here for the test)" <<'X'
kubectl -n team-a patch resourcequota gpu-quota --type=merge -p '{"spec":{"hard":{"requests.cpu":"16","requests.memory":"64Gi"}}}'
for v in tp2 dp2; do
  kubectl -n team-a delete deploy vllm-qwen3 --ignore-not-found; sleep 10
  if [ $v = tp2 ]; then yq '(select(.kind == "Deployment") | .spec.template.spec.containers[0]) |= (.args += ["--tensor-parallel-size=2"] | .resources.requests."nvidia.com/gpu" = 2 | .resources.limits."nvidia.com/gpu" = 2)' vllm-fixed.yaml | kubectl apply -f -
  else yq '(select(.kind == "Deployment") | .spec.replicas) = 2' vllm-fixed.yaml | kubectl apply -f -; fi
  kubectl -n team-a rollout status deploy/vllm-qwen3 --timeout=900s || { kubectl -n team-a logs deploy/vllm-qwen3 --tail=60; exit 1; }
done
kubectl -n team-a get pods -l app=vllm-qwen3; kubectl -n team-a delete deploy vllm-qwen3
X
step 2 "Prefix caching on and off" 2400 needs=4a <<'X'
kubectl -n team-a delete deploy vllm-qwen3 --ignore-not-found; sleep 10; mkdir -p results
F="--max-model-len=8192 --gpu-memory-utilization=0.90"; U=http://localhost:8000/v1; M=http://localhost:8000/metrics
vllm_up qwen3-0.6b Qwen/Qwen3-0.6B $F --enable-prefix-caching
for s in shared unique; do python bench/bench_llm.py --url $U --scenario $s --metrics-url $M --out results/${s}_on.json | tail -3; done
vllm_up qwen3-0.6b Qwen/Qwen3-0.6B $F --no-enable-prefix-caching
for s in shared unique; do python bench/bench_llm.py --url $U --scenario $s --metrics-url $M --out results/${s}_off.json | tail -3; done
MLOPS_ROUTE=gpu python bench/record.py prefix --shared-on results/shared_on.json --shared-off results/shared_off.json \
  --unique-on results/unique_on.json --unique-off results/unique_off.json --engine "vLLM $(grep ^VLLM= ../../platform/versions.env | cut -d' ' -f1), Qwen3-0.6B, 1x RTX 4090" | tee p.log
cat p.log >> "$LOGS/facts"; vllm_down
X
step 3 "TP2 versus DP2, measured" 2400 <<'X'
mkdir -p results; U=http://localhost:8000/v1
for v in tensor-parallel-size data-parallel-size; do
  GPUS=all vllm_up qwen3-0.6b Qwen/Qwen3-0.6B --max-model-len=8192 --gpu-memory-utilization=0.90 --$v=2
  python bench/bench_llm.py --url $U --scenario shared --concurrency 1  --requests 30  --out results/${v}_c1.json  | tail -1
  python bench/bench_llm.py --url $U --scenario shared --concurrency 32 --requests 200 --out results/${v}_c32.json | tail -1
  fact "$v=2: $(jq .summary.tok_per_s_user_p50 results/${v}_c1.json) tok/s per user at 1, $(jq .summary.aggregate_tok_per_s results/${v}_c32.json) tok/s total at 32"
done; vllm_down
X
step 4 "Multi-LoRA: 4 adapters or 1 at a time" 2400 needs=4a <<'X'
mkdir -p results; T="tone-formal tone-arabic tone-brief"
for n in 4 1; do
  vllm_up qwen3-0.6b Qwen/Qwen3-0.6B --max-model-len=8192 --gpu-memory-utilization=0.90 --enable-lora --max-loras=$n --max-lora-rank=8 \
    --lora-modules tone-formal=/adapters/tone-formal tone-arabic=/adapters/tone-arabic tone-brief=/adapters/tone-brief
  python bench/bench_llm.py --url http://localhost:8000/v1 --scenario lora --adapters $T --mix 60 30 10 --requests 150 --concurrency 16 --out results/lora$n.json | tail -8
  fact "max-loras $n: TTFT p95 $(jq -c .summary.ttft_ms_p95_by_adapter results/lora$n.json)"
done; vllm_down
MLOPS_ROUTE=gpu python bench/record.py lora --max-loras-4 results/lora4.json --max-loras-1 results/lora1.json --adapters $T
X
