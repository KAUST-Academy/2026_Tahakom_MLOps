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

Ship version 2 that is slow on 20 % of requests: `tools/ship.sh 2 200 0.2`.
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
kubectl -n team-a-staging delete analysisrun --all            # without this, retry re-reads the failed run and stays aborted
kubectl argo rollouts retry rollout intent -n team-a-staging  # the same slow release runs again, and aborts again
tools/ship.sh 1                                               # the fix, as a new release: version 1, no injected latency
kubectl argo rollouts promote intent -n team-a-staging        # skips the 10 % pause; once more at 50 % to reach 100 %
kubectl argo rollouts undo intent -n team-a-staging           # back to the previous revision: time the return (about 4 min)
```

`undo` goes through every step and analysis again. Shipping the stable release again (`tools/ship.sh 2`) is
not a rollback to time: its template matches the stable revision, so the Rollout returns to it at once, with no canary.

## Step 4 - Fast, error-free and wrong (25 min)

Ship version 2 that is wrong on 30 % of requests (cluster: `tools/ship.sh 2 0 0 0.3`):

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
tools/ship.sh 2 0 0 0.3                                       # aborted on golden-set-accuracy (0.65 in the dry run)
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
statements and answers PROMOTE or BLOCK; CI runs it before `tools/ship.sh`.

```bash
make -C ../../capstone label-queue                   # one more store for the access drill
python tools/governance_gate.py --approver "$(whoami)" --record     # needs $COURSE_IMAGE: the tuple must hold a real digest
```

Expected: `ropa`, `dsr` and `tuple` pass; `model_card` passes only if you
filled every TODO in C03.2 Step 5 (if you skipped C03.2, `model_card` fails
with `missing: run C03.2 Step 5` and the gate answers BLOCK: that is the only
failure you may accept). Now break it the way real drift happens:
in `capstone/deploy/platform/kafka-topics.yaml` change `retention.ms` of
`support.requests` to `2592000000` (30 days), rerun the gate, read the failing
line and its owner, then revert and rerun until it says PROMOTE (or BLOCK on `model_card` alone).

Questions:

1. The access drill searched every ML store that exists (the training and evaluation snapshots and the label
   queue; the capstone's feature table too, once you build it) and named two model versions trained on a
   snapshot containing the customer. Which of those answers
   could your team produce today for its own system, and within 30 days?
2. Retention drifted in a config file nobody thought of as "privacy". Who
   owns the fix, and why must the gate fail rather than warn?
3. The gate reports readiness items for the draft amendments to the PDPL
   Implementing Regulation (not failures today). Which one would change your
   architecture, not just a document?

Lab X3 (extension) continues with erasure, the breach clock and log scanning.

## Stretch - blue-green (optional, if time remains)

Same Rollout with `strategy.blueGreen`: a preview Service,
`autoPromotionEnabled: false` and `prePromotionAnalysis` with the golden-set
template. What does blue-green cost that canary does not, and when is it worth it?

## Evidence

`canary`, `release_tuple`, `governance_gate` in `evidence/C10.1/`.

```bash
make -C ../.. evidence-check LAB=C10.1
```
