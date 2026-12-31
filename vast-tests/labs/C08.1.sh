#!/usr/bin/env bash
. "$(dirname "$0")/../lib.sh"
lab_begin C08.1 "Tiers, caching and an edge node" labs/C08.1-tiers-and-caching
require "the baseline model" "C03.1 step 4" '[ -f artifacts/candidates/baseline/model.onnx ]'
cleanup() { docker rm -f triton; pkill -f mlopslab.serve:app; pkill -f tiers.ingress:app; pkill -f tiers.results:app; }

step 1 "Contracts" 60 <<'X'
python bench/cache_bench.py contracts
X
step 2 "Three tiers, cache on and off" 300 <<'X'
(cd ../.. && MODEL_PATH=artifacts/candidates/baseline/model.onnx MODEL_VERSION=1 bg pred uvicorn mlopslab.serve:app --port 8080)
bg results uvicorn tiers.results:app --port 9301
PREDICTOR_URL=http://localhost:8080 RESULTS_URL=http://localhost:9301 bg ingress uvicorn tiers.ingress:app --port 9300
CACHE=off PREDICTOR_URL=http://localhost:8080 RESULTS_URL=http://localhost:9301 bg nocache uvicorn tiers.ingress:app --port 9310
for u in 8080/readyz 9301/stats 9300/stats 9310/stats; do wait_http http://localhost:$u 60; done
python bench/cache_bench.py cache --requests 3000 | tee c.log; cat c.log >> "$LOGS/facts"
X
step 3 "New model version, no stale answers" 200 needs=2 <<'X'
pkill -f mlopslab.serve:app; sleep 2
(cd ../.. && MODEL_PATH=artifacts/candidates/baseline/model.onnx MODEL_VERSION=2 bg pred uvicorn mlopslab.serve:app --port 8080); wait_http http://localhost:8080/readyz 60
python bench/cache_bench.py version --ingress http://localhost:9300 --predictor http://localhost:8080
jq -e '.data.invalidation_ok == true' ../../evidence/C08.1/cache_benchmark.json
X
step 4 "Stop the prediction tier" 120 needs=3 <<'X'
(sleep 1; pkill -f mlopslab.serve:app) & python bench/cache_bench.py failure --ingress http://localhost:9300 | tee f.log; expect '"503"' f.log
X
step 5 "Triton as the prediction tier" 600 needs=2 <<'X'
set -a; . ../../platform/versions.env; set +a; R=$PWD/../C05.1-serving-platforms/model_repository
[ -d $R ] || (cd ../C05.1-serving-platforms && python build_repository.py --model ../../artifacts/candidates/baseline/model.onnx --device cpu --out model_repository)
docker rm -f triton 2> /dev/null || true
docker run -d --name triton -p 8000:8000 -v $R:/models nvcr.io/nvidia/tritonserver:${TRITON}-py3 tritonserver --model-repository=/models
wait_http http://localhost:8000/v2/health/ready 180
PREDICTOR_KIND=triton PREDICTOR_URL=http://localhost:8000 RESULTS_URL=http://localhost:9301 bg ingress2 uvicorn tiers.ingress:app --port 9320; wait_http http://localhost:9320/stats 60
curl -s localhost:9320/v1/intent -H 'content-type: application/json' -d '{"texts":["I lost my card"]}' | tee t.json; jq -e .model_version t.json
(sleep 1; docker stop triton) & python bench/cache_bench.py failure --ingress http://localhost:9320 --replaced-by "triton (KServe v2 protocol)"
X
step 6 "Edge node" 400 needs=2 <<'X'
rm -rf edge-channel edge-state; M=../../artifacts/candidates/baseline/model.onnx
python edge/edge_node.py publish --model "$M" --version 1
python edge/edge_node.py run --requests 600 --outage 150:400 --update-at 250
python edge/edge_node.py publish --model "$M" --version 2
python edge/edge_node.py run --requests 100 --update-at 50
python edge/edge_node.py publish --model "$M" --version 3 --tamper
python edge/edge_node.py run --requests 50 --update-at 1 --record | tee e.log; expect rejected e.log
X
