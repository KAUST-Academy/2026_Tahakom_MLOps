# Lab C10.1 - Verified Canary Rollback

**Day 10 - AI Deployment and Governance - 120 min (C10.2, the capstone demonstration, follows)**

Release a model version through measured traffic steps with automated
analysis, ship a bad version and watch the analysis abort it and return the
stable version, then ship a version that is fast, error-free and wrong, watch
it *pass*, and add the golden-set check that stops it. The rollback restores a
tuple (image, model version, configuration, feature schema), not just an image.
Last, you put a privacy and governance gate in front of the whole release: it
decides whether a canary may start at all.

| Route | Controller | Traffic |
|---|---|---|
| Cluster | Argo Rollouts + Gateway API plugin, Envoy Gateway, Prometheus analysis | k6 at 50 rps through the gateway |
| CPU | `tools/canary_local.py`: two real servers, the same steps, conditions and failure limit | built-in open-loop load |

Rolling, blue-green and canary are all in the Day 10 slides; this lab practises
canary because it is the one that needs analysis. Blue-green is the optional
stretch at the end.

## Step 1 - Read the release (15 min)

`rollouts/rollout.yaml`: 10 % -> 2 min -> 50 % -> 2 min -> 100 %, analysis from
step 1, `abortScaleDownDelaySeconds`. `rollouts/analysis-template.yaml`: error
rate and p95, every 30 s, `failureLimit: 1`. Why does a failure limit of 1 (two
failed measurements) beat 0 for a noisy metric? What would you set for a metric
that is noisy at 10 % traffic?

## Step 2 - A clean release (20 min)

Cluster route prerequisites (a fresh kind cluster has none of them):

- `$COURSE_IMAGE` exported as `REGISTRY/mlops-labs@sha256:...` that the nodes can pull (C02.1 Step 1; on kind
  `localhost:5001/mlops-labs@sha256:...`), and the namespace: `kubectl create ns team-a-staging`.
- `icop-intent` versions **1 and 2** in the *cluster* MLflow, with the `onnx.digest` tag (C04.1 registers
  one on the laptop only). One-line fallback, from `Code/`:
  `kubectl -n mlops port-forward svc/mlflow 5000:5000 & sleep 3; MLFLOW_TRACKING_URI=http://localhost:5000 python scripts/seed_cluster_model.py --versions 2; kill %1`
- CPU sizing on kind: `REPLICAS=2` (the Rollout asks for 4 pods of about 200 MB; the Docker VM has no room).
  Scale Kubeflow, Kafka and Argo CD to 0 for this lab (Argo CD's controller is a StatefulSet):
  `for ns in kubeflow kafka argocd; do kubectl -n $ns scale deploy,statefulset --all --replicas=0; done`.
  Scale them back (`--replicas=1`) only with 12 GB or more for Docker: in the dry run, on 10 GB with C04.2's release
  still deployed, the control plane ran out of memory and its controllers crash-looped until Kubeflow and Kafka
  went back to 0 (the cluster recovered within 3 minutes).

```bash
cd labs/C10.1-canary-rollback
ARCH=$(kubectl get nodes -o jsonpath='{.items[0].status.nodeInfo.architecture}')   # amd64, or arm64 on Apple Silicon
sed "s#linux-amd64#linux-$ARCH#" rollouts/plugin-config.yaml | kubectl apply -f - && kubectl -n argo-rollouts rollout restart deploy/argo-rollouts
kubectl apply -f rollouts/gateway.yaml -f rollouts/podmonitor.yaml     # Gateway `inference`; Prometheus scrapes the Rollout's pods
sed -e "s#COURSE_IMAGE_DIGEST#$COURSE_IMAGE#g" -e "s#^  replicas: 4#  replicas: ${REPLICAS:-4}#" rollouts/rollout.yaml \
  | kubectl apply -f - -f rollouts/services-route.yaml -f rollouts/analysis-template.yaml
kubectl -n team-a-staging get pods -w                                  # wait for the pods to be Ready, Ctrl-C
# kind: the Envoy service has no external IP, so reach the gateway through a port-forward
kubectl -n envoy-gateway-system port-forward "$(kubectl -n envoy-gateway-system get svc -o name \
  -l gateway.envoyproxy.io/owning-gateway-name=inference)" 8081:80 > /dev/null 2>&1 &
GATEWAY=localhost:8081                                                 # elsewhere: the gateway's address
k6 run -e URL="http://$GATEWAY/v1/predict" k6/canary.js &
# Wait for a healthy v1 baseline and collect separate gateway and model logs.
# Complete the C03.2 card, create the course fixtures, and set real values first.
export APPROVER GATEWAY_LOG MODEL_LOG COURSE_IMAGE
python ../../capstone/features/make_customer_features.py
make -C ../../capstone label-queue
tools/ship.sh 2                                   # version 2, clean: watch 10 -> 50 -> 100
kubectl argo rollouts get rollout intent -n team-a-staging -w
kubectl get httproute intent -n team-a-staging -o jsonpath='{.spec.rules[0].backendRefs[*].weight}' ; echo
```

Apply the PodMonitor before shipping: Prometheus must scrape the Rollout's pods (label `app: intent`), because
every analysis query reads their metrics (without it the analysis errors on an empty result and aborts even a
clean release). The first scrape can take up to a few minutes: check Status > Targets for `podMonitor/team-a-staging/intent`.
If the controller logs `configmaps is forbidden`, the ClusterRole in `plugin-config.yaml` was not applied.
k6 runs 60 minutes, through Step 4: every analysis needs its traffic (with no requests the queries return
nothing and even a clean release aborts). Stop it and the port-forward at the end of the lab: `kill %1 %2` (or `kill $(jobs -p)`).

## Step 3 - A slow canary aborts (25 min)

Ship version 2 that is slow on 20 % of requests: `DEMO_FAULTS=1 tools/ship.sh 2 200 0.2`.
Expected: `RolloutAborted` on `p95-latency-ms` at the 10 % step, HTTPRoute
weights back to 100/0 within seconds. Time it from the abort event to stable
100 % and healthy, then:

```bash
python tools/record_cluster.py --rollback-seconds "$ROLLBACK_S"
# CPU route:
python tools/canary_local.py --fault latency
```

Why did the abort trigger on the latency metric and not on errors? What did
the HTTPRoute weights look like during the abort? Then use each control once:

```bash
# First archive this revision with record_cluster.py and verify accepted.json.
# Preserve all AnalysisRuns. If the controller reuses a failed run, inspect it
# and start a reviewed replacement release instead of purging the namespace.
kubectl argo rollouts retry rollout intent -n team-a-staging  # watch the retry and verify its analysis
tools/ship.sh 1                                               # the fix, as a new release: version 1, no injected latency
kubectl argo rollouts promote intent -n team-a-staging        # skips the 10 % pause; once more at 50 % to reach 100 %
kubectl argo rollouts undo intent -n team-a-staging           # back to the previous revision: time the return (about 4 min)
```

`undo` goes through every step and analysis again. Shipping the stable release again (`tools/ship.sh 2`) is
not a rollback to time: its template matches the stable revision, so the Rollout returns to it at once, with no canary.

## Step 4 - Fast, error-free and wrong (25 min)

Ship version 2 that is wrong on 30 % of requests (cluster: `DEMO_FAULTS=1 tools/ship.sh 2 0 0 0.3`):

```bash
python tools/canary_local.py --fault wrong            # promoted: every service metric is green
python tools/canary_local.py --fault wrong --golden   # aborted: golden-set accuracy about 0.6
```

Cluster: the wrong release is promoted (every service metric green). Undo it, add the golden-set probe to the
Rollout's analysis (a Job on the course image, substituted as in Step 2), and ship it again:

```bash
kubectl argo rollouts undo intent -n team-a-staging           # a good stable first: re-shipping the stable template starts no canary
sed "s#COURSE_IMAGE_DIGEST#$COURSE_IMAGE#" rollouts/analysis-template-quality.yaml | kubectl apply -f -
kubectl -n team-a-staging patch rollout intent --type=json \
  -p '[{"op":"add","path":"/spec/strategy/canary/analysis/templates/-","value":{"templateName":"intent-canary-quality"}}]'
DEMO_FAULTS=1 tools/ship.sh 2 0 0 0.3                                       # aborted on golden-set-accuracy (0.65 in the dry run)
```

Which signal caught it, and why can't latency
or error metrics ever catch it? Where does the golden set come from, who owns
it, and how often must it be refreshed?

## Step 5 - The rollback is a tuple (15 min)

A rollback that restores the old image but keeps the new feature schema can be
worse than no rollback. Read the `release.mlops/tuple` annotation; in your
deploy repository, put image digest, model version, serving config and feature
schema version in one values file so `git revert` restores all four together.

KServe variant (Serverless mode only): `kserve/canary-isvc.yaml`
(`canaryTrafficPercent: 10`, roll back by setting 0).

## Step 6 - The privacy and governance gate before promotion (20 min)

A canary measures the service. It cannot tell you whether the release is
allowed: whether the record of processing activities (RoPA) still matches
what is deployed, whether a data subject request could be answered today, and
whether the model card is finished. `tools/governance_gate.py` checks those
statements and answers PROMOTE or BLOCK; `tools/ship.sh` gates the exact candidate before patching.
Use a named reviewer, two separate nonempty, readable log files from the reviewed
run and the approved image digest. Verify their origin before shipping. The reviewer
field records a name and does not authenticate it. Keep sample faults in staging.
The initial v1 installation is a baseline. Use the script for all candidate changes.
If the resource version changes, inspect the live Rollout and rerun the gate.

```bash
make -C ../../capstone label-queue                   # refresh the fourth store
kubectl -n team-a-staging get rollout intent -o json > /tmp/intent-current.json
python tools/governance_gate.py --route cluster --rollout /tmp/intent-current.json --approver "$APPROVER" --logs "$GATEWAY_LOG" "$MODEL_LOG"
python tools/governance_gate.py --demo  # rehearsal only
```

Expected: `ropa`, `dsr` and `tuple` pass; `model_card` passes only if you
filled every TODO in C03.2 Step 5 (if you skipped C03.2, `model_card` fails
with `missing: run C03.2 Step 5` and the gate answers BLOCK: complete the card before shipping). Now break it the way real drift happens:
in `capstone/deploy/platform/kafka-topics.yaml` change `retention.ms` of
`support.requests` to `2592000000` (30 days), rerun the gate, read the failing
line and its owner, then revert and rerun until it says PROMOTE.

Questions:

1. The access drill searched every ML store that exists (the training and evaluation snapshots and the label
   queue; the capstone feature table is also required at M6) and named two model versions trained on a
   snapshot containing the customer. Which of those answers
   could your team produce today for its own system, and within 30 days?
2. Retention drifted in a config file nobody thought of as "privacy". Who
   owns the fix, and why must the gate fail rather than warn?
3. The gate reports readiness items for the draft amendments to the PDPL
   Implementing Regulation (not failures today). Which one would change your
   architecture, not just a document?

Lab X3 (extension) continues with erasure, the breach clock and log scanning.

## Stretch - blue-green (optional, if time remains)

For the optional blue-green exercise, create `intent-active` and `intent-preview` Services in `team-a-staging`. Set `strategy.blueGreen.activeService` and `previewService` to those names, disable automatic promotion and reference `intent-preview-quality` in `prePromotionAnalysis.templates`. Use the preview probe below. Keep `analysis-template-quality.yaml` for the canary.

```bash
sed "s#COURSE_IMAGE_DIGEST#${COURSE_IMAGE:?Set the reviewed image digest}#g" rollouts/analysis-preview.yaml | kubectl apply -f -
```

Check the preview model version and analysis result before promoting. What does blue-green cost that canary does not, and when is it worth it?

## Evidence

`canary`, `release_tuple`, `governance_gate` in `evidence/C10.1/`.

```bash
make -C ../.. evidence-check LAB=C10.1
```

## Slide 707 examples

These optional alternatives use their own selectors and Services, separate from
the canary. Complete the staging setup first. Ensure MLflow has model version 1,
the image includes the golden fixtures and the namespace has room for the
replicas. Set `COURSE_IMAGE` to the approved repository with its SHA-256 digest.
Replace the example model card URL in the chosen manifest with the team's URL.
Run from the C10.1 lab directory. Choose one strategy per exercise.

For a rolling update, apply the Deployment and its Service.

```bash
python ../../scripts/render_image.py rollouts/deployment-rolling.yaml "$COURSE_IMAGE" | kubectl apply -f -
```

For blue-green, install the check before the Rollout and its two Services.

```bash
python ../../scripts/render_image.py rollouts/analysis-preview.yaml "$COURSE_IMAGE" | kubectl apply -f -
python ../../scripts/render_image.py rollouts/rollout-bluegreen.yaml "$COURSE_IMAGE" | kubectl apply -f -
```

The initial deployment establishes the active revision. To exercise promotion,
change the fetched version, MODEL_VERSION, version label and release annotation
together for an available second model. Reapply the workload. Check the preview
version and analysis result before manually promoting the blue-green revision.

### Cluster evidence at M6

Build both fixture splits, the M2 customer features and the M5 label queue before
the first canary. The access drill uses a fresh directory each time. A missing
store blocks promotion. Complete all six C03.2 sections and review their content.
The automatic check validates structure and placeholders. Human review remains
necessary. A failed log scan and a failed RoPA comparison have separate owners.

Record immediately after measuring recovery and before undo. The recorder
requires an AnalysisRun owned by this Rollout UID with a matching revision
annotation. If none matches, inspect the controller metadata before proceeding.
The cluster ship script records the gate with the cluster route. Local demo
mode cannot create promotion evidence.

### Evidence retention and release identity

The tuple identifies the image, model, feature schema and SHA-256 digest of the
declared server command, arguments, environment and environment sources. Each
fault setting is included. Any change to these fields requires a matching
annotation. External references identify their declared source, not mutable
contents, so pin external configuration versions separately. Use the updated
baseline Rollout in a fresh sandbox before the exercise.

After timing rollback, run `python tools/record_cluster.py --rollback-seconds "$ROLLBACK_S"`
before retry or undo. This saves the matching AnalysisRuns and release record
under `evidence/C10.1/history/cluster/<release hash>/<revision>/<run ID>/`
relative to Code/. The gate runs before deployment and is archived against the
parent revision. The recorder links it by release identity and Rollout UID.
Keep the directory private because it contains analysis details. Preserve all
AnalysisRuns during the lab. If separate maintenance later requires cleanup,
first verify the archive, UID, revision and exact run name with the instructor.
Never remove runs from other releases.

`evidence/C10.1/accepted.json` indexes the evidence set, including an observed
abort if the exercise intentionally triggered one. This index does not approve
the failed candidate. Local exercises go under `history/cpu/` and never replace
the indexed cluster files. Use `make -C capstone evidence` from Code/ to
rebuild the index. A rehearsal alone cannot meet the cluster requirement.
