#!/usr/bin/env bash
. "$(dirname "$0")/../lib.sh"
lab_begin C06.2 "Multi-camera inference capacity" labs/C06.2-multicamera-capacity
cleanup() { docker rm -f ds kafka-test; docker compose -f rtsp/docker-compose.yaml down; }

step 2b "Capacity worksheet, fixture" 60 <<'X'
python tools/capacity.py --runs fixtures/worksheet_inputs.json --target-fps 30 --headroom 0.2 | tee c.log; expect 'capacity' c.log
X
step 3b "Privacy check on the fixtures" 60 <<'X'
must_fail "violating|forbidden" python tools/check_events.py --events fixtures/sample_events.jsonl
python tools/check_events.py --events fixtures/clean_events.jsonl
X
require "Docker with GPUs" "setup.sh step 4" '[ -f "$WORK/.docker-gpu" ]'

step 0 "DeepStream image, PeopleNet, sample clip" 1800 <<'X'
export DSV=$(sed -n 's/^DEEPSTREAM=\([^ ]*\).*/\1/p' ../../platform/versions.env); export DS=nvcr.io/nvidia/deepstream:$DSV-triton-multiarch
docker pull -q $DS
P=$WORK/models/peoplenet; mkdir -p $P; U="https://api.ngc.nvidia.com/v2/models/org/nvidia/team/tao/peoplenet/deployable_quantized_onnx_v2.6.3/files?redirect=true&path"
for f in resnet34_peoplenet_int8.onnx resnet34_peoplenet_int8.txt labels.txt; do [ -s $P/$f ] || curl -fsSL "$U=$f" -o $P/$f; done
cp -n $P/resnet34_peoplenet_int8.onnx $P/resnet34_peoplenet.onnx || true; ls -la $P; head -3 $P/labels.txt
docker rm -f ds 2> /dev/null || true
docker run --rm --entrypoint cat $DS /opt/nvidia/deepstream/deepstream/samples/streams/sample_1080p_h264.mp4 > rtsp/sample_1080p_h264.mp4; ls -la rtsp
# The container sees one GPU: the lab's parser averages over every GPU it finds.
docker run -d --name ds --gpus device=0 --network host --entrypoint sleep -e NVIDIA_DRIVER_CAPABILITIES=all -v $CODE:$CODE -v $WORK/models:/models -w $PWD $DS infinity
docker exec ds sh -c 'for t in deepstream-app envsubst dcgmi nvidia-smi python3; do printf "%s: " $t; which $t || echo missing; done' | tee t.txt; sed 's/^/- DeepStream image, /' t.txt >> "$LOGS/facts"
X
step 1 "4 and 16 sources, FP16" 1200 needs=0 known="parse_run.py ignores dcgmi output; sync=0 runs faster than 30 fps" <<'X'
for n in 4 16; do docker exec ds tools/scale.sh $n fp16 0; done
for n in 4 16; do fact "$n sources fp16: $(jq -c . results/run-$n-fp16-i0.json)"; jq -e '.fps_per_stream_mean > 0' results/run-$n-fp16-i0.json; done
jq -e '.sm_active != null' results/run-16-fp16-i0.json
X
step 1b "16 sources, INT8, interval 1" 900 needs=0 known="int8-calib-file is in the wrong section of the config" <<'X'
docker exec ds tools/scale.sh 16 int8 1; fact "16 sources int8: $(jq -c . results/run-16-int8-i1.json)"
jq -e '.fps_per_stream_mean > 0' results/run-16-int8-i1.json
X
step 1c "DeepStream's own log" 400 needs=0 <<'X'
docker exec ds sh -c 'export NUM_SOURCES=4 INTERVAL=0 TRACKER_CONFIG=/opt/nvidia/deepstream/deepstream/samples/configs/deepstream-app/config_tracker_NvDCF_max_perf.yml ENABLE_KAFKA=0 KAFKA_HOST=localhost PRECISION_CONFIG=$PWD/deepstream/pgie_peoplenet_int8.txt; envsubst < deepstream/ds_app.txt.tmpl > /tmp/a.txt; timeout 60 deepstream-app -c /tmp/a.txt' > ds.log 2>&1 || true
grep -iE 'error|warn|unknown|fail' ds.log | sort | uniq -c | sort -rn | head -20 || true; grep PERF ds.log | tail -3
X
step 2 "Capacity worksheet from our runs" 60 needs=1 <<'X'
python tools/capacity.py --runs results/run-*.json --target-fps 30 --headroom 0.2 | tee c.log; cat c.log >> "$LOGS/facts"
X
step 3 "Events to Kafka and the privacy check" 600 needs=0 known="msgconv.txt is looked up next to the rendered config in /tmp" <<'X'
kafka_up
docker exec -e ENABLE_KAFKA=1 -e KAFKA_HOST=localhost ds tools/scale.sh 4 fp16 0
timeout 60 kcat -b localhost:9092 -t ds-events -C -o -200 -e > events.jsonl || timeout 60 kafkacat -b localhost:9092 -t ds-events -C -o -200 -e > events.jsonl
wc -l events.jsonl; [ -s events.jsonl ]; head -1 events.jsonl; python tools/check_events.py --events events.jsonl
X
step 3c "ROI counter in Python" 300 needs=0 <<'X'
docker exec ds sh -c 'python3 -c "import pyservicemaker" 2> /dev/null || pip install --break-system-packages /opt/nvidia/deepstream/deepstream/service-maker/python/pyservicemaker*.whl; timeout 120 python3 deepstream/roi_counter.py' | tee roi.log; expect people_in_roi roi.log
X
step 4 "Drop a camera" 400 needs=0 <<'X'
docker compose -f rtsp/docker-compose.yaml up -d; sleep 10
# The script needs deepstream-app and docker in one place: this wrapper runs deepstream-app in the container.
printf '#!/bin/sh\nexec docker exec ds deepstream-app "$@"\n' > $WORK/bin/deepstream-app; chmod +x $WORK/bin/deepstream-app
( tail -F /tmp/ds-rtsp.log 2> /dev/null | while read -r l; do echo "$(date +%s) $l"; done > ds-times.log ) & T=$!
sleep 1; tools/reconnect_test.sh | tee recovery.json; kill $T 2> /dev/null || true; docker exec ds pkill deepstream-app || true; rm $WORK/bin/deepstream-app
grep -c PERF /tmp/ds-rtsp.log; grep PERF ds-times.log | tail -14
python - <<'P' | tee r.txt
import re
rows = [(int(l.split()[0]), [float(x) for x in re.findall(r"([\d.]+) \(", l)]) for l in open("ds-times.log") if "**PERF" in l]
rows = [r for r in rows if len(r[1]) == 2]; down = [t for t, f in rows if f[1] < 1]
print(max(0, next(t for t, f in rows if t > down[-1]) - down[0] - 20) if down and rows[-1][0] > down[-1] else -1)
P
S=$(tail -1 r.txt); [ "$S" != -1 ]; fact "camera 2 back after about $S s (5 s resolution)"
[ -s events.jsonl ] && E=events.jsonl || E=fixtures/clean_events.jsonl
MLOPS_ROUTE=gpu python tools/record_recovery.py --drill recovery.json --reconnect-seconds "$S" --events $E
X
