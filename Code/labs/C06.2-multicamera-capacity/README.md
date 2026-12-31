# Lab C06.2 - Multi-Camera Inference Capacity

**Day 6 - Performance Optimization - 120 min + 30 min capstone thread**

You run a DeepStream pipeline (decode, batch, detect, track, emit events) over
4 then 16 file sources, find which of the two ceilings binds (decoder or
inference), change precision and inference interval and measure again, emit
metadata-only events to Kafka and check them against the privacy contract, and
drop a camera to see the pipeline reconnect.

| Route | What runs |
|---|---|
| GPU | DeepStream container (`nvcr.io/nvidia/deepstream:<version>-triton-multiarch`) on the L4 node; PeopleNet from NGC |
| CPU | Steps 2 and 4 from `fixtures/worksheet_inputs.json` (illustrative inputs, labelled as such in evidence) and the event checker on `fixtures/sample_events.jsonl`; read the configs for Steps 1 and 3 |

DeepStream configs use the GKeyFile format: comments must be on their own
line, never after a value. Step 3 needs `kcat` (not in `make venv`: `brew install kcat`, `apt install kafkacat`, or run it as a pod:
`kubectl run kcat -i --rm --restart=Never --image=edenhill/kcat:1.7.1 -- -b "$KAFKA_HOST:9092" -t ds-events -C -o -200 -e > events.jsonl`).
GPU prerequisites: the deployable ONNX PeopleNet
(`nvidia/tao/peoplenet` on NGC; the instructor pins the version and mirrors it
to the shared PVC at `/models/peoplenet`), and the sample clip from the container.

## Step 1 - Read the pipeline (10 min)

The stream muxer limits the batch to the number of sources. After the first input arrives, it waits up to 33 ms for a full batch, about one frame period at 30 fps. It can emit a partial batch. With `interval=1`, PeopleNet skips one batch between inferences. A camera may be absent from a batch. NvDCF tracks objects between detections. Check both the fakesink and message broker settings in `deepstream/ds_app.txt.tmpl`.

## Step 2 - Scale and find the binding ceiling (40 min, GPU)

```bash
cd labs/C06.2-multicamera-capacity
tools/scale.sh 4  fp16 0
tools/scale.sh 16 fp16 0
tools/scale.sh 16 int8 1
python tools/capacity.py --runs results/run-*.json --target-fps 30 --headroom 0.2
#   CPU route:
python tools/capacity.py --runs fixtures/worksheet_inputs.json --target-fps 30 --headroom 0.2
```

The illustrative CPU worksheet gives 15, 9 and 23 streams respectively with 20% headroom. When throughput is below 98% of target or the two estimated ceilings differ by at most 1% of the larger estimate, the cause remains undetermined. Profile both stages. A run needs a valid decoder reading, plus SM activity in (0, 1] near target. Keep CPU fixture evidence separate from measured results.

## Step 3 - Events and the privacy contract (25 min)

```bash
KAFKA_HOST=course-kafka-kafka-bootstrap.kafka     # or your broker
ENABLE_KAFKA=1 KAFKA_HOST="$KAFKA_HOST" tools/scale.sh 4 fp16 0
kcat -b "$KAFKA_HOST:9092" -t ds-events -C -o -200 -e > events.jsonl
python tools/check_events.py --events events.jsonl
python tools/check_events.py --events fixtures/sample_events.jsonl     # fails: a thumbnail slipped in
python tools/check_events.py --events fixtures/clean_events.jsonl      # passes (the same events without it)
```

The contract: ids, class, box, timestamp, camera id; no pixels. Where in the
pipeline would a thumbnail be added, and who must approve it? (A config change
to the message converter: a privacy review, Day 10.)

Then rebuild the pipeline in code with the ROI counter probe:
`python3 deepstream/roi_counter.py` (pyservicemaker). The probe reads metadata
only.

## Step 4 - Drop a camera (25 min, GPU)

```bash
cp /opt/nvidia/deepstream/deepstream/samples/streams/sample_1080p_h264.mp4 rtsp/
docker compose -f rtsp/docker-compose.yaml up -d
tools/reconnect_test.sh | tee recovery.json
RECONNECT_S=...   # seconds from `rtsp-reconnect`/PERF lines in $LOG (/tmp/ds-rtsp.log): publisher back -> camera 2 above 0 fps
python tools/record_recovery.py --drill recovery.json --reconnect-seconds "$RECONNECT_S" --events events.jsonl
```

Camera 2's publisher stops for 20 s. Camera 1 must keep its frame rate (one
source must not stall the batch: `live-source=1` and the push timeout), and
camera 2 must come back on its own (`rtsp-reconnect-interval-sec`).

CPU route: the drill cannot run, so record it as such (label `not-run`, no reconnect number):

```bash
python tools/record_recovery.py --not-run --events fixtures/clean_events.jsonl
```

This records the privacy check on the clean fixture only. (Pointing `--events` at
`sample_events.jsonl` records a privacy "failure" that is the fixture's deliberate thumbnail,
and the record says so.)

## Evidence

`capacity`, `recovery` in `evidence/C06.2/`.

```bash
make -C ../.. evidence-check LAB=C06.2
```

## Capstone thread (30 min)

Video is not part of the capstone service. Use the thread to add the capacity
method (two ceilings, declared headroom) to your capstone's capacity plan for
the classifier: same arithmetic, different ceilings.
