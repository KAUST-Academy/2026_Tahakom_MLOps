#!/usr/bin/env bash
. "$(dirname "$0")/../lib.sh"
lab_begin C06.1 "Optimization gates" labs/C06.1-optimization-gates
require "the baseline model" "C03.1 step 4" '[ -f artifacts/candidates/baseline/model.onnx ]'
cleanup() { docker rm -f triton-int8; }

step 1 "Provider ladder: CPU, CUDA, TensorRT" 1200 known="TensorRT is not installed in Dockerfile.gpu; onnxruntime-gpu may not match its CUDA" <<'X'
M=../../artifacts/candidates/baseline/model.onnx; rm -rf /tmp/trt-cache; mkdir -p results
GPUS=device=0 in_gpu_image python opt/ep_ladder.py --model $M --providers CPU CUDA TensorRT --trt-cache /tmp/trt-cache --out results/ladder.json
jq -r '.lanes[] | "\(.ep) \(.run): active \(.active_providers | join(","))"' results/ladder.json | tee -a "$LOGS/facts"
jq -e '[.lanes[] | select(.ep=="CUDA") | .active_providers | index("CUDAExecutionProvider")] | any' results/ladder.json
jq -e '[.lanes[] | select(.ep=="TensorRT") | .active_providers | index("TensorrtExecutionProvider")] | any' results/ladder.json
X
step 1b "trtexec lane in the course GPU image" 900 known="trtexec is not in the course GPU image" <<'X'
mkdir -p results; python opt/save_calib.py --recipe indomain --out results/calib_indomain.npz
GPUS=device=0 in_gpu_image gpu/trt_lane.sh ../../artifacts/candidates/baseline/model.onnx results/calib_indomain.npz
X
step 1c "trtexec lane in the Triton sdk image" 900 <<'X'
mkdir -p results; python opt/save_calib.py --recipe indomain --out results/calib_indomain.npz
export TRITON=$(sed -n 's/^TRITON=\([^ ]*\).*/\1/p' ../../platform/versions.env)
docker run --rm --gpus device=0 -v $CODE:$CODE -w $PWD nvcr.io/nvidia/tritonserver:${TRITON}-py3-sdk sh -c \
  'which trtexec polygraphy; pip install -q polygraphy "nvidia-modelopt[onnx]" 2>&1 | tail -1; OUT=/tmp/trt gpu/trt_lane.sh ../../artifacts/candidates/baseline/model.onnx results/calib_indomain.npz'
X
step 2 "Quantize with two calibration sets" 600 <<'X'
python opt/quantize.py --model ../../artifacts/candidates/baseline/model.onnx --out results/quant
X
step 3 "The gate" 900 needs=2 <<'X'
[ -f results/ladder.json ] || python opt/ep_ladder.py --model ../../artifacts/candidates/baseline/model.onnx --providers CPU --out results/ladder.json
python opt/ep_ladder.py --model results/quant/indomain_all/model.int8.onnx --out results/ladder_int8.json
python opt/gate.py --quant results/quant --ladder results/ladder.json results/ladder_int8.json | tee g.log
expect '^mismatched +FAIL' g.log; expect '^indomain_all +PASS' g.log
X
step 4 "Serve the INT8 model" 900 needs=2 <<'X'
export TRITON=$(sed -n 's/^TRITON=\([^ ]*\).*/\1/p' ../../platform/versions.env); docker rm -f triton-int8 2> /dev/null || true
python ../C05.1-serving-platforms/build_repository.py --model results/quant/indomain_all/model.int8.onnx --out model_repository_int8
docker run -d --name triton-int8 --cpuset-cpus 0,1 -p 8000:8000 -p 8001:8001 -p 8002:8002 \
  -v $PWD/model_repository_int8:/models nvcr.io/nvidia/tritonserver:${TRITON}-py3 tritonserver --model-repository=/models --strict-model-config=true
wait_http http://localhost:8000/v2/health/ready 180 || { docker logs --tail 40 triton-int8; exit 1; }
taskset -c 2,3 python ../C05.1-serving-platforms/bench/load.py --target triton --url http://localhost:8000 \
  --model-file model_repository_int8/icop_intent_onnx/1/model.onnx --cpus 2 --replicas 2 --quick --out results/triton_int8.json
fact "INT8 knee: $(jq -c .knee results/triton_int8.json)"
X
