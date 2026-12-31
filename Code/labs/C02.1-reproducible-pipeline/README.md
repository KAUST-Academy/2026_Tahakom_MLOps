# Lab C02.1 - Reproducible Pipeline Execution

**Day 2 - Production ML Pipelines - 120 min + 30 min capstone thread**

One pipeline, four pure steps (validate, transform, train, evaluate), run
locally and in one orchestrator (Kubeflow Pipelines v2 on the cluster route,
Airflow 3 on the CPU route; you read the other). You show a controlled retry and
prove that a repeated run produces byte-identical outputs. Then the two inputs
batch pipelines rarely show in class: a live event stream landed with no loss
and no duplicates through a consumer crash, and a feature store whose training
and serving answers you prove identical, and then break.

| Route | Orchestrator | Stream | Feature store |
|---|---|---|---|
| GPU / cloud | KFP on the team cluster (`platform/bootstrap.sh --only kfp`); Airflow read-only | Kafka (Strimzi, topic `support.raw`) | Feast, SQLite online store |
| CPU | Airflow in Docker on the laptop; KFP compile-only (inspect the IR YAML) | `LogBus`: a file log with Kafka's offset contract | Feast, SQLite online store |

The training here is CPU-only by design: orchestration is the subject, not FLOPs.

**Your own Windows PC:** set it up with [C01.1's OWN_GPU.md](../C01.1-gpu-container-isolation/OWN_GPU.md) (prerequisites and
Python environment), then follow the CPU route. If you use conda, run `make venv-feast PY=/usr/bin/python3` in Step 5.

## Requirements and run times

| Need | Value |
|---|---|
| GPU | none (`run_local.py` puts under 1 GB on a GPU if it finds one) |
| Cluster route | `platform/bootstrap.sh` with `kfp` and `strimzi`, `COURSE_IMAGE` (3.2 GB), 2.3 GB of memory for the three Kafka brokers |
| CPU route | Docker, see [Two routes](../../README.md#two-routes-through-every-lab) |

Tested on 31 December 2026: 46 vCPU, 98 GB RAM, Ubuntu 22.04, a kind cluster. Command time only, without reading:

| Step | Time |
|---|---|
| 1 local run with a retry | 30 s |
| 2 repeat | 25 s |
| 3 KFP run | 3 min (5 min the first time) |
| 3 Airflow, with the image build | 4 min |
| 4 stream, local | 10 s |
| 4 stream, Kafka in the cluster | 2 min |
| 5 Feast | 40 s, with the install |

## Read first (10 min)

`pipeline/steps.py`. Find, for each step: its typed inputs, its outputs, the
cache key formula, and where it commits its result marker. Answer: what makes
a re-run a cache hit, and which change invalidates `train` but not `transform`?

## Step 1 - Run locally, with a controlled retry (15 min)

```bash
cd labs/C02.1-reproducible-pipeline
FAIL_ONCE=transform python pipeline/run_local.py      # transform fails once, retried, run succeeds
python pipeline/run_local.py                          # every step is a cache hit now
```

Read `attempts` in the output. Then change one parameter (`--epochs 4`) and
predict which steps re-run before you run it.

`ValueError` (bad data) is never retried; `RuntimeError` (transient) is. Why
must a data validation failure not be retried by the orchestrator?

## Step 2 - Prove repeatability (10 min)

```bash
python pipeline/run_local.py --repeat
```

Two runs in fresh work directories, every output digest compared. The model
digest is over tensor bytes, so it is independent of the pickle container.
Then break it on purpose: in `transform`, replace the hash-based split with
`bucket = np.random.rand(len(df))`, rerun `--repeat`, and record which digests
changed and why everything downstream changed with them. Put the line back.
(Thread count does not break this small CPU model; on GPU, non-deterministic
kernels do. Day 3 returns to that.)

## Step 3 - One orchestrator, for real (25 min)

Run the orchestrator your route has; read the other one's definition and fill
its column of the Step 6 table from the code.

Cluster route, Kubeflow Pipelines v2. First the course image, pinned by digest (GPU route: your
instructor gives you `COURSE_IMAGE`; CPU/kind route: build it once, about 6 min and 2.8 GB, from the repo root
with the registry from `platform/kind/local-registry.sh`). Build it BEFORE `platform/bootstrap.sh` if you can: building next to the
full platform takes Docker's memory, and the cluster's controllers crash-loop for about 10 minutes afterwards (they recover on their own):

```bash
export REGISTRY=localhost:5001                                 # CPU/kind route
docker build -t $REGISTRY/mlops-labs:dev ../.. && docker push $REGISTRY/mlops-labs:dev
export COURSE_IMAGE=$(docker buildx imagetools inspect $REGISTRY/mlops-labs:dev --format '{{json .Manifest}}' \
    | jq -r '"'$REGISTRY'/mlops-labs@" + .digest')
echo $COURSE_IMAGE            # must contain @sha256:; --compile AND --submit read it, so export it in the shell you submit from
pip install kfp-kubernetes                                     # if the compile says "kfp-kubernetes is missing"
```

```bash
kubectl apply -f orchestrators/kfp/work-pvc.yaml
python orchestrators/kfp/pipeline.py --compile intent_pipeline.yaml
grep -n "maxRetryCount\|image:" intent_pipeline.yaml | head       # every component pinned by digest
kubectl -n kubeflow port-forward svc/ml-pipeline-ui 8888:80 &
python orchestrators/kfp/pipeline.py --submit --host http://localhost:8888 --fail-once transform
# prints "run id: <uuid>"; copy it:  export KFP_RUN_ID=<uuid>   (a FutureWarning from kfp is harmless)
python pipeline/record_orchestrator.py --engine kfp --artifact intent_pipeline.yaml \
  --trigger manual --run-id "$KFP_RUN_ID" --retry-observed transform --config-lines 120
kill %1                                      # stop the port-forward when you are done
```

Keep the id of the *first* run (the one with `--fail-once`): only that run shows the retried pod.
A second run with the same flag cache-hits `validate` and `transform` and shows no retry.

In the UI open the run graph: typed artifacts (Dataset, Model, Metrics), the
retried pod for `transform`, and the artifact lineage. Submit a second run with
no failure: which tasks show the cache icon, and why does KFP's cache differ
from the step cache inside `steps.py`?

CPU route, Airflow 3 in Docker:

```bash
docker compose -f orchestrators/airflow/docker-compose.yaml up --build -d   # first build: about 10 min (torch, course deps)
docker compose -f orchestrators/airflow/docker-compose.yaml logs airflow | grep -i "password"
# UI: http://localhost:8080 (the kind cluster uses host port 8088, so there is no clash) -> c021_intent_pipeline -> Trigger with config {"fail_once": "transform"}
python pipeline/record_orchestrator.py --engine airflow --artifact orchestrators/airflow/intent_pipeline_dag.py \
  --trigger manual --run-id "$DAG_RUN_ID" --retry-observed transform --config-lines 70   # run id from the UI
```

Watch `transform` go to `up_for_retry`, then succeed. In the run's XCom, find
the digests: `validate`, `transform` and the metrics match Step 2. The model digest can differ: the image
trains on Linux with its own torch build, whose floating-point kernels change the last bits of the weights
(on a Mac in the dry run: same metrics digest, different model digest). Then compile the KFP pipeline
(`python orchestrators/kfp/pipeline.py --compile intent_pipeline.yaml`) and
answer the KFP questions above from the IR YAML.

## Step 4 - Land a live event stream: no loss, no duplicates (25 min)

Batch pipelines read partitions; something has to write them from a stream.
`streaming/ingest.py` replays a day of support traffic as events (with the
faults a real upstream has: 3 % producer resends, 1 % invalid events, 2 %
late arrivals) and a consumer lands them in daily partitions.

```bash
python streaming/ingest.py reset
python streaming/ingest.py produce                       # 2060 events, 2000 unique
python streaming/ingest.py consume --crash-after 3       # dies like kill -9 after landing batch 3
python streaming/ingest.py consume                       # resumes from the committed offset
python streaming/ingest.py verify --record               # PASS: no loss, no duplicate rows, every invalid event in the DLQ
```

Cluster route: create the Kafka cluster and the topic, then run the same five commands in a pod
(the brokers are reachable inside the cluster only). Offsets are Kafka's, the code is the same:

```bash
kubectl apply -f streaming/kafka-cluster.yaml
kubectl -n kafka wait kafka/course-kafka --for=condition=Ready --timeout=10m
kubectl apply -f streaming/topic.yaml
kubectl -n kafka run stream --image=$COURSE_IMAGE --env=KAFKA_BOOTSTRAP=course-kafka-kafka-bootstrap.kafka:9092 --command -- sleep 7200
kubectl -n kafka wait pod/stream --for=condition=Ready --timeout=5m
kubectl -n kafka exec -it stream -- bash                 # then: cd labs/C02.1-reproducible-pipeline; run the five commands; exit
# back outside the pod: copy the record, delete the pod and the brokers
kubectl -n kafka cp stream:evidence/C02.1/stream_ingest.json ../../evidence/C02.1/stream_ingest.json
kubectl -n kafka delete pod stream
kubectl delete -f streaming/topic.yaml -f streaming/kafka-cluster.yaml
```

Read `consume()` and `land()` first, then predict and check:

1. The crash happened after batch 3 was written and before its offset was
   committed. How many events were delivered twice (`events_redelivered`),
   and why are there still no duplicate rows?
2. Producer resends are not replays: same `message_id`, different offset.
   Which line drops them, and what would a database sink use instead?
3. Late events landed in `date=2026-04-05` and `-06`, partitions that may
   already be published. What does C02.2 have to wait for before publishing?
4. The DLQ holds more events than there are invalid ids. Why, and does it matter?

Then the anti-pattern, in a second root:

```bash
python streaming/ingest.py reset --root ../../data/work/c021-bad
python streaming/ingest.py produce --root ../../data/work/c021-bad
python streaming/ingest.py consume --root ../../data/work/c021-bad --commit-before-write --crash-after 3
python streaming/ingest.py consume --root ../../data/work/c021-bad --commit-before-write
python streaming/ingest.py verify --root ../../data/work/c021-bad       # FAIL: about 190 events lost
```

Committing before writing is what auto-commit does. Which Kafka consumer
setting must therefore be off in `capstone/services/stream.py`?

## Step 5 - Training/serving feature parity with Feast (25 min)

The capstone's customer features live in a Feast project
(`capstone/features/feature_repo`). Feast pins its own pandas, so it runs in a
separate environment (about a minute to install):

```bash
cd ../.. && make venv-feast
.venv-feast/bin/python capstone/features/make_customer_features.py
.venv-feast/bin/python capstone/features/parity_test.py --record                  # PASS
.venv-feast/bin/python capstone/features/parity_test.py --materialize-lag-days 1  # FAIL: stale online store
cd labs/C02.1-reproducible-pipeline
```

Read `feature_repo/definitions.py` (entity, source, feature view with TTL and
tags) and `parity_test.py`. The first run compares, for 120 customers at the
same timestamp, what training sees (`get_historical_features`, a point-in-time
join) with what serving sees (`get_online_features`). The second run is the bug
the test exists for: a materialization job that stopped a day ago. Training and
serving now disagree about the same customer, and no service metric would notice.

Questions: why must the training join be point-in-time and not "latest value"?
Which of the three classic causes (materialization not run, TTL shorter than
the snapshot cadence, a transformation implemented twice) does a scheduled
parity test catch, and which does it not?

## Step 6 - Compare and close (10 min)

Fill this from what you saw (one column from running, one from reading); it goes
into your evidence notes.

| | Airflow 3 | KFP v2 |
|---|---|---|
| Unit of execution | task in a worker | container per component |
| Artifact typing and lineage | XCom values you design | typed artifacts in ML Metadata |
| Retry granularity and backoff | | |
| Caching | | |
| Triggers available | schedule, assets, API | API, recurring runs |
| Who on your team operates it | | |

Stretch (after class): run the orchestrator you only read.

## Evidence

`run_manifest`, `retry`, `repeatability`, `orchestrator`, `stream_ingest`, `feature_parity` in `evidence/C02.1/`.

```bash
make -C ../.. evidence-check LAB=C02.1
```

## Capstone thread (30 min, M2)

Copy `pipeline/steps.py` into your team repository as `pipelines/intent/` and
choose your orchestrator for the capstone in `docs/decisions/0001-orchestrator.md`
(one page: context, decision, consequences). The CT trigger on Day 4 calls it.

## Troubleshooting

- KFP pods `ImagePullBackOff`: `COURSE_IMAGE` still the placeholder digest (re-export it, recompile and resubmit), or the registry needs an imagePullSecret in `kubeflow`.
- `ImportError: cannot import name 'kubernetes' from 'kfp'`: `pip install kfp-kubernetes`.
- KFP `train` Pending with `Insufficient memory`: give Docker more memory (the full CPU platform needs 10 GB or more); the lab asks only 1 GiB for `train`.
- KFP retry loops forever on `transform`: the PVC is not mounted, so the fail-once flag is lost with each pod.
- Airflow DAG import error `No module named steps`: the compose file mounts `steps.py` next to the DAG; check the volume paths.
- `verify` reports `lost` after a clean run: an earlier `--commit-before-write` run used the same root; `reset` and start again.
- Kafka producer prints `Coordinator load in progress`: the brokers have just started; it retries by itself.
- `consume` waits about 10 s after a crash: Kafka holds the dead consumer's partition until its session ends.
- Airflow image build fails on package versions: usually PyPI did not answer for one package; run the build again.
- Kafka route replays old events: the topic keeps a day of history. Delete and re-create `support.raw`, or use a new `--root` and group.
- Feast `ModuleNotFoundError`: run Feast commands with `.venv-feast/bin/python`, not the course venv.
- Digests differ between your laptop and the cluster: different torch/numpy builds. That is a finding: pin the image, not the laptop.
