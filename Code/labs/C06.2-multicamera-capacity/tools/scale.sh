#!/usr/bin/env bash
# Run the reference pipeline at N sources and capture FPS, SM/tensor activity and decoder use.
#   tools/scale.sh 4 fp16 0          # sources, precision (fp16|int8), interval
#   tools/scale.sh 16 int8 1
# Writes results/run-<N>-<prec>-i<interval>.json. Run inside the DeepStream container on the GPU node.
set -euo pipefail
N=${1:?sources}; PREC=${2:-fp16}; INTERVAL=${3:-0}; SECS=${SECS:-60}
HERE="$(cd "$(dirname "$0")/.." && pwd)"; mkdir -p "$HERE/results"
TRACKER_CONFIG=${TRACKER_CONFIG:-/opt/nvidia/deepstream/deepstream/samples/configs/deepstream-app/config_tracker_NvDCF_max_perf.yml}
export NUM_SOURCES=$N INTERVAL TRACKER_CONFIG ENABLE_KAFKA=${ENABLE_KAFKA:-0} KAFKA_HOST=${KAFKA_HOST:-localhost}
export PRECISION_CONFIG="$HERE/deepstream/pgie_peoplenet_${PREC}.txt"
CFG=$(mktemp --suffix=.txt); envsubst < "$HERE/deepstream/ds_app.txt.tmpl" > "$CFG"
sed -i "s/^batch-size=16$/batch-size=$N/" "$PRECISION_CONFIG"
LOG=$(mktemp)
dcgmi dmon -e 1002,1004 -d 1000 > "$LOG.dcgm" 2>/dev/null &   # 1002 SM active, 1004 tensor active
DCGM=$!
nvidia-smi dmon -s u -d 1 > "$LOG.smi" 2>/dev/null &          # columns: sm mem enc dec
SMI=$!
timeout "$SECS" deepstream-app -c "$CFG" > "$LOG" 2>&1 || true
kill $DCGM $SMI 2>/dev/null || true
python3 "$HERE/tools/parse_run.py" --log "$LOG" --dcgm "$LOG.dcgm" --smi "$LOG.smi" \
  --sources "$N" --precision "$PREC" --interval "$INTERVAL" --out "$HERE/results/run-$N-$PREC-i$INTERVAL.json"
