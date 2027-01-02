#!/usr/bin/env bash
# Tahakom MLOps course v6.7
# TensorRT 11.x, ModelOpt ONNX, Polygraphy and ONNX Runtime. Run on the target GPU.
set -euo pipefail
MODEL=${1:?usage: trt_lane.sh model.onnx [calib.npz]}
CALIB=${2:-}
OUT=${OUT:-results/trt}; mkdir -p "$OUT"
SHAPES="input_ids:1x64,attention_mask:1x64"
OPT="input_ids:16x64,attention_mask:16x64"
MAX="input_ids:64x64,attention_mask:64x64"
[[ -r "$MODEL" && ( -z "$CALIB" || -r "$CALIB" ) ]] || { echo "Check input files" >&2; exit 2; }
polygraphy surgeon sanitize "$MODEL" --fold-constants -o "$OUT/model.sanitized.onnx"
python -m modelopt.onnx.autocast --onnx_path "$OUT/model.sanitized.onnx" \
  --output_path "$OUT/model.fp16.onnx"
time trtexec --onnx="$OUT/model.fp16.onnx" --skipInference \
  --minShapes=$SHAPES --optShapes=$OPT --maxShapes=$MAX --saveEngine="$OUT/fp16.plan" \
  --timingCacheFile="$OUT/timing.cache"
for B in 1 16 64; do
  trtexec --loadEngine="$OUT/fp16.plan" --shapes=input_ids:${B}x64,attention_mask:${B}x64 \
    --warmUp=500 --iterations=1000
done
if [[ -n "$CALIB" ]]; then
  python -m modelopt.onnx.quantization --onnx_path="$OUT/model.sanitized.onnx" --quantize_mode=int8 \
    --calibration_data="$CALIB" --output_path="$OUT/model.int8.qdq.onnx"
  trtexec --onnx="$OUT/model.int8.qdq.onnx" --minShapes=$SHAPES --optShapes=$OPT \
    --maxShapes=$MAX --saveEngine="$OUT/int8.plan" --skipInference
  polygraphy run "$OUT/model.int8.qdq.onnx" --trt --onnxrt --atol 1e-2 --rtol 1e-2
fi
