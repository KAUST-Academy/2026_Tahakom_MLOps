#!/usr/bin/env bash
# QUICK=1 rehearses the load tests (1 repeat); compare.py then refuses to rank them.
. "$(dirname "$0")/../lib.sh"
lab_begin C05.1 "Serving platform comparison" labs/C05.1-serving-platforms
require "the baseline model" "C03.1 step 4" '[ -f artifacts/candidates/baseline/model.onnx ]'
cleanup() { . "$TESTS/step.sh"; docker rm -f triton triton-gpu; ray stop --force; pkill -f 'uvicorn mlopslab.serve'; kubectl -n team-a delete isvc icop-intent-triton; kubectl -n team-a delete pod repo-loader bench --ignore-not-found; }

step 1 "Model repository" 120 <<'X'
python build_repository.py --model ../../artifacts/candidates/baseline/model.onnx --device cpu --out model_repository
find model_repository -maxdepth 3 | sort
export TRITON=$(sed -n 's/^TRITON=\([^ ]*\).*/\1/p' ../../platform/versions.env) Q=${QUICK:+--quick}
X
step 2 "Triton, CPU" 2400 needs=1 <<'X'
docker rm -f triton 2> /dev/null || true
docker run -d --name triton --cpuset-cpus 0,1 -p 8000:8000 -p 8001:8001 -p 8002:8002 \
  -v $PWD/model_repository:/models nvcr.io/nvidia/tritonserver:${TRITON}-py3 \
  tritonserver --model-repository=/models --strict-model-config=true
wait_http http://localhost:8000/v2/health/ready 180 || { docker logs --tail 40 triton; exit 1; }
curl -s localhost:8000/v2/models/icop_intent | jq .
taskset -c 2,3 python bench/load.py --target triton --url http://localhost:8000 \
  --model-file model_repository/icop_intent_onnx/1/model.onnx --cpus 2 --replicas 2 $Q --out results/triton.json
curl -s localhost:8002/metrics | grep -E 'nv_inference_(count|exec_count)\{model="icop_intent_onnx"'
X
step 2g "Triton, GPU" 2400 needs=1 <<'X'
docker rm -f triton-gpu triton 2> /dev/null || true
python build_repository.py --model ../../artifacts/candidates/baseline/model.onnx --device gpu --out model_repository_gpu
docker run -d --name triton-gpu --gpus device=0 --cpuset-cpus 0,1 -p 8000:8000 -v $PWD/model_repository_gpu:/models nvcr.io/nvidia/tritonserver:${TRITON}-py3 \
  tritonserver --model-repository=/models --strict-model-config=true
wait_http http://localhost:8000/v2/health/ready 240 || { docker logs --tail 60 triton-gpu; exit 1; }
taskset -c 2,3 python bench/load.py --target triton --url http://localhost:8000 --model-file model_repository_gpu/icop_intent_onnx/1/model.onnx --cpus 2 --replicas 2 $Q --out results/triton_gpu.json
nvidia-smi --query-gpu=memory.used --format=csv,noheader
fact "Triton knee, GPU: $(jq -c .knee results/triton_gpu.json)"; docker rm -f triton-gpu
X
step 2t "Triton with TensorRT" 900 needs=1 <<'X'
docker rm -f triton-gpu triton 2> /dev/null || true
python build_repository.py --model ../../artifacts/candidates/baseline/model.onnx --device gpu --trt --out model_repository_trt
docker run -d --name triton-gpu --gpus device=0 -p 8000:8000 -v $PWD/model_repository_trt:/models nvcr.io/nvidia/tritonserver:${TRITON}-py3 tritonserver --model-repository=/models --strict-model-config=true
wait_http http://localhost:8000/v2/health/ready 400 || { docker logs --tail 60 triton-gpu; exit 1; }
docker logs triton-gpu 2>&1 | grep -iE 'tensorrt|trt' | tail -5; docker rm -f triton-gpu
X
step 3 "KServe" 1500 needs=1 <<'X'
kubectl create ns team-a --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f kserve/inferenceservice-triton.yaml
kubectl -n team-a wait pod/repo-loader --for=condition=Ready --timeout=120s
kubectl -n team-a cp model_repository repo-loader:/mnt/models/
kubectl -n team-a wait isvc/icop-intent-triton --for=condition=Ready --timeout=1200s
X
step 3a "KServe bench pod, as in the README" 1500 needs=3 known="team-a enforces Pod Security restricted: a plain kubectl run pod is refused" <<'X'
D=$(jq -r .onnx_digest model_repository/REPOSITORY.json); mkdir -p results
kubectl -n team-a run bench --rm -i --restart=Never --image "$COURSE_IMAGE" -- sh -c \
  "cd /course/labs/C05.1-serving-platforms && python bench/load.py --target kserve \
   --url http://icop-intent-triton-predictor.team-a --network-path cluster-ip --cpus 2 --replicas 2 $Q \
   --model-digest $D --out /tmp/k.json >/dev/null && cat /tmp/k.json" > results/kserve.json
jq .knee results/kserve.json
X
step 3b "KServe bench pod, allowed by the namespace" 1500 needs=3 <<'X'
D=$(jq -r .onnx_digest model_repository/REPOSITORY.json); mkdir -p results; kubectl -n team-a delete pod bench --ignore-not-found
kubectl apply -f - <<Y
apiVersion: v1
kind: Pod
metadata: {name: bench, namespace: team-a}
spec:
  restartPolicy: Never
  securityContext: {runAsNonRoot: true, runAsUser: 10001, seccompProfile: {type: RuntimeDefault}}
  containers:
    - name: bench
      image: $COURSE_IMAGE
      securityContext: {allowPrivilegeEscalation: false, capabilities: {drop: [ALL]}}
      command: ["sh", "-c", "cd /course/labs/C05.1-serving-platforms && python bench/load.py --target kserve --url http://icop-intent-triton-predictor.team-a --network-path cluster-ip --cpus 2 --replicas 2 $Q --model-digest $D --out /tmp/k.json >/dev/null && cat /tmp/k.json"]
Y
wait_pod team-a bench 1200; kubectl -n team-a logs bench > results/kserve.json; jq .knee results/kserve.json
kubectl -n team-a delete isvc icop-intent-triton
X
step 4 "Ray Serve" 2400 needs=1 <<'X'
pip install -q "ray[serve]"; pip install -q "protobuf<7"; docker rm -f triton 2> /dev/null || true
cd ray; MODEL_PATH=../../../artifacts/candidates/baseline/model.onnx bg ray taskset -c 0,1 serve run app:app; cd ..
for i in $(seq 1 60); do curl -s -X POST localhost:8000/ -d '{"text": "I lost my card"}' | has intent && break; sleep 2; done
curl -sf -X POST localhost:8000/ -d '{"text": "I lost my card"}' || { cat "$LOGS/ray.out" | tail -40; exit 1; }
taskset -c 2,3 python bench/load.py --target ray --url http://localhost:8000 --model-file ../../artifacts/candidates/baseline/model.onnx --cpus 2 --replicas 2 $Q --out results/ray.json
stop ray; ray stop --force
X
step 5 "Batch, online and async contracts" 400 needs=1 <<'X'
python contracts/batch_score.py --input ../../data/fixtures/test.parquet --out results/scored.parquet --target local --batch 64
(cd ../.. && MODEL_PATH=artifacts/candidates/baseline/model.onnx bg ref uvicorn mlopslab.serve:app --port 8081 --workers 2)
MODEL_URL=http://localhost:8081 bg jobs uvicorn contracts.async_jobs:app --port 8090
wait_http http://localhost:8081/readyz 60; wait_http http://localhost:8090/docs 30
python contracts/check_contracts.py --online http://localhost:8081 --online-target ref --jobs http://localhost:8090 --batch-meta results/scored.json --out results/contracts.json
X
step 6 "Compare Triton and Ray" 60 needs=2,4,5 <<'X'
python compare.py --results results/triton.json results/ray.json --repo model_repository/REPOSITORY.json --contracts results/contracts.json | tee c.log
cat c.log >> "$LOGS/facts"
X
