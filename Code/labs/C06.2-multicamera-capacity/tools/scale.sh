#!/usr/bin/env bash
# Tahakom MLOps course v6.7
# Run the reference pipeline at N sources and capture FPS, SM/tensor activity and decoder use.
#   tools/scale.sh 4 fp16 0          # sources, precision (fp16|int8), interval
#   tools/scale.sh 16 int8 1
# Writes results/run-<N>-<prec>-i<interval>.json. Run inside the DeepStream container on the GPU node.
set -euo pipefail
N=${1:?sources}; PREC=${2:-fp16}; INTERVAL=${3:-0}; SECS=${SECS:-60}
HERE="$(cd "$(dirname "$0")/.." && pwd)"; mkdir -p "$HERE/results"
TRACKER_CONFIG=${TRACKER_CONFIG:-/opt/nvidia/deepstream/deepstream/samples/configs/deepstream-app/config_tracker_NvDCF_max_perf.yml}
export NUM_SOURCES=$N INTERVAL TRACKER_CONFIG ENABLE_KAFKA=${ENABLE_KAFKA:-0} KAFKA_HOST=${KAFKA_HOST:-localhost}
[[ "$N" =~ ^[1-9][0-9]*$ && "$INTERVAL" =~ ^[0-9]+$ && "$PREC" =~ ^(fp16|int8)$ ]] || exit 2
RUN=$(mktemp -d)
export PRECISION_CONFIG="$RUN/detector.txt"
CFG="$RUN/app.txt"
LOG="$RUN/run.log"
cleanup() {
  if [[ -n "${DCGM:-}" ]]; then kill "$DCGM" 2>/dev/null || true; fi
  if [[ -n "${SMI:-}" ]]; then kill "$SMI" 2>/dev/null || true; fi
  rm -rf "$RUN"
}
trap cleanup EXIT
# Render per run so a 4-source test cannot change the next 16-source test.
sed -E "s/^batch-size=.*/batch-size=$N/; s/_b[0-9]+_gpu/_b${N}_gpu/" \
  "$HERE/deepstream/pgie_peoplenet_${PREC}.txt" > "$PRECISION_CONFIG"
envsubst < "$HERE/deepstream/ds_app.txt.tmpl" > "$CFG"
sed -i "s|^msg-conv-config=.*|msg-conv-config=$HERE/deepstream/msgconv.txt|" "$CFG"
dcgmi dmon -e 1002,1004 -d 1000 > "$LOG.dcgm" 2>/dev/null &   # 1002 SM active, 1004 tensor active
DCGM=$!
nvidia-smi dmon -s u -d 1 > "$LOG.smi" 2>/dev/null &          # columns: sm mem enc dec
SMI=$!
timeout "$SECS" deepstream-app -c "$CFG" > "$LOG" 2>&1 || {
  rc=$?
  if [[ "$rc" != 124 ]]; then tail -30 "$LOG" >&2; exit "$rc"; fi
}
kill "$DCGM" "$SMI" 2>/dev/null || true
wait "$DCGM" "$SMI" 2>/dev/null || true
DCGM= SMI=
python3 "$HERE/tools/parse_run.py" --log "$LOG" --dcgm "$LOG.dcgm" --smi "$LOG.smi" \
  --sources "$N" --precision "$PREC" --interval "$INTERVAL" --out "$HERE/results/run-$N-$PREC-i$INTERVAL.json"
