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
line, never after a value. GPU prerequisites: the deployable ONNX PeopleNet
(`nvidia/tao/peoplenet` on NGC; the instructor pins the version and mirrors it
to the shared PVC at `/models/peoplenet`), and the sample clip from the container.

## Step 1 - Read the pipeline (10 min)

`deepstream/ds_app.txt.tmpl`: sources -> `nvstreammux` (batch = sources, push
timeout = one frame period) -> PeopleNet (`interval`) -> NvDCF tracker -> fakesink
and the message broker. What does `interval=1` trade, and why can the tracker
make it acceptable?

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

Read the decode and compute ceilings per run. If DEC % barely moves while fps
per stream drops, decode was never the bottleneck: inference was. After INT8
and `interval=1`, both ceilings meet: what is the next change that would help,
and which would not? (More GPUs or a smaller detector for inference; a second
decoder-rich GPU for decode.)

## Step 3 - Events and the privacy contract (25 min)

```bash
KAFKA_HOST=course-kafka-kafka-bootstrap.kafka     # or your broker
ENABLE_KAFKA=1 KAFKA_HOST="$KAFKA_HOST" tools/scale.sh 4 fp16 0
kcat -b "$KAFKA_HOST:9092" -t ds-events -C -o -200 -e > events.jsonl
python tools/check_events.py --events events.jsonl
python tools/check_events.py --events fixtures/sample_events.jsonl     # fails: a thumbnail slipped in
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
python tools/record_recovery.py --drill recovery.json --reconnect-seconds "$RECONNECT_S"   # from the log --events events.jsonl
```

Camera 2's publisher stops for 20 s. Camera 1 must keep its frame rate (one
source must not stall the batch: `live-source=1` and the push timeout), and
camera 2 must come back on its own (`rtsp-reconnect-interval-sec`).

CPU route: `python tools/record_recovery.py --drill <(echo '{"route":"cpu"}') --reconnect-seconds 0 --events fixtures/sample_events.jsonl`
records the privacy check only; mark the drill as not run.

## Evidence

`capacity`, `recovery` in `evidence/C06.2/`.

```bash
make -C ../.. evidence-check LAB=C06.2
```

## Capstone thread (30 min)

Video is not part of the capstone service. Use the thread to add the capacity
method (two ceilings, declared headroom) to your capstone's capacity plan for
the classifier: same arithmetic, different ceilings.
