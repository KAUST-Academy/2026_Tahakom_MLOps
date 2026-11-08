#!/usr/bin/env bash
# GPU route: TensorRT engines and NVIDIA ModelOpt quantization for the same ONNX model.
# Run inside the course GPU image (Dockerfile.gpu) or tritonserver -py3-sdk (has trtexec).
set -euo pipefail
MODEL=${1:?usage: trt_lane.sh model.onnx [calib.npz]}
CALIB=${2:-}
OUT=${OUT:-results/trt}; mkdir -p "$OUT"
SHAPES="input_ids:1x64,attention_mask:1x64"
OPT="input_ids:16x64,attention_mask:16x64"
MAX="input_ids:64x64,attention_mask:64x64"

polygraphy surgeon sanitize "$MODEL" --fold-constants -o "$OUT/model.sanitized.onnx"

# FP16 engine; time the build (it is the cold start you would pay at every pod start without a cache)
/usr/bin/time -f "fp16 build %e s" trtexec --onnx="$OUT/model.sanitized.onnx" --fp16 \
  --minShapes=$SHAPES --optShapes=$OPT --maxShapes=$MAX --saveEngine="$OUT/fp16.plan" \
  --timingCacheFile="$OUT/timing.cache" 2>&1 | tail -3
for B in 1 16 64; do
  trtexec --loadEngine="$OUT/fp16.plan" --shapes=input_ids:${B}x64,attention_mask:${B}x64 \
    --warmUp=500 --iterations=1000 2>&1 | grep -E "Throughput|Latency: min" | sed "s/^/batch $B: /"
done

# INT8 via ModelOpt (explicit QDQ, calibration from in-domain token ids saved by opt/save_calib.py)
if [[ -n "$CALIB" ]]; then
  python -m modelopt.onnx.quantization --onnx_path="$OUT/model.sanitized.onnx" --quantize_mode=int8 \
    --calibration_data="$CALIB" --output_path="$OUT/model.int8.qdq.onnx"
  trtexec --onnx="$OUT/model.int8.qdq.onnx" --int8 --fp16 --minShapes=$SHAPES --optShapes=$OPT --maxShapes=$MAX \
    --saveEngine="$OUT/int8.plan" 2>&1 | tail -2
  polygraphy run "$OUT/model.int8.qdq.onnx" --trt --onnxrt --int8 --atol 1e-2 --rtol 1e-2 | tail -5
fi
