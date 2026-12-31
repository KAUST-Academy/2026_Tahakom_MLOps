#!/usr/bin/env bash
# Tahakom MLOps course v6.4
# Drop camera 2 for 20 s while the pipeline runs, then measure how long reconnection took.
# Pipeline: deepstream-app with deepstream/ds_rtsp.txt (type=4 sources, rtsp-reconnect-interval-sec=5).
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
LOG=${LOG:-/tmp/ds-rtsp.log}
deepstream-app -c "$HERE/deepstream/ds_rtsp.txt" > "$LOG" 2>&1 &
DS=$!
sleep 30
docker compose -f "$HERE/rtsp/docker-compose.yaml" stop cam2; DROP=$(date +%s.%N)
sleep 20
docker compose -f "$HERE/rtsp/docker-compose.yaml" start cam2; BACK=$(date +%s.%N)
sleep 40
kill $DS 2>/dev/null || true
python3 - "$LOG" "$DROP" "$BACK" <<'PY'
import json, re, sys
log, drop, back = open(sys.argv[1]).read().splitlines(), float(sys.argv[2]), float(sys.argv[3])
perf = [l for l in log if l.startswith("**PERF:")]
recon = [l for l in log if re.search(r"(?i)reconnect", l)]
print(json.dumps({"event": "camera 2 publisher stopped for 20 s", "reconnect_log_lines": recon[:5],
                  "perf_samples_after_restart": perf[-3:], "publisher_down_s": round(back - drop, 1)}, indent=2))
PY
