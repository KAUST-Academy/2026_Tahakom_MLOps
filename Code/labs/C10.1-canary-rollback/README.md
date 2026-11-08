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

```bash
cd labs/C10.1-canary-rollback
kubectl apply -f rollouts/plugin-config.yaml && kubectl -n argo-rollouts rollout restart deploy/argo-rollouts
sed "s#COURSE_IMAGE_DIGEST#$COURSE_IMAGE#g" rollouts/rollout.yaml | kubectl apply -f - -f rollouts/services-route.yaml \
  -f rollouts/analysis-template.yaml
k6 run -e URL="http://$GATEWAY/v1/predict" k6/canary.js &
tools/ship.sh 2                                   # version 2, clean: watch 10 -> 50 -> 100
kubectl argo rollouts get rollout intent -n team-a-staging -w
kubectl get httproute intent -n team-a-staging -o jsonpath='{.spec.rules[0].backendRefs[*].weight}' ; echo
```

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
the HTTPRoute weights look like during the abort? Then fix, `kubectl argo
rollouts retry rollout intent`, promote, and finally `undo` to the previous
revision and time the return.

## Step 4 - Fast, error-free and wrong (25 min)

Ship version 2 that is wrong on 30 % of requests (cluster: `tools/ship.sh 2 0 0 0.3`):

```bash
python tools/canary_local.py --fault wrong            # promoted: every service metric is green
python tools/canary_local.py --fault wrong --golden   # aborted: golden-set accuracy about 0.6
```

Cluster: add `rollouts/analysis-template-quality.yaml` to the Rollout's
`analysis.templates` and repeat. Which signal caught it, and why can't latency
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
python tools/governance_gate.py --approver "$(whoami)" --record
```

Expected: `ropa`, `dsr` and `tuple` pass; `model_card` passes only if you
filled every TODO in C03.2 Step 5. Now break it the way real drift happens:
in `capstone/deploy/platform/kafka-topics.yaml` change `retention.ms` of
`support.requests` to `2592000000` (30 days), rerun the gate, read the failing
line and its owner, then revert and rerun until it says PROMOTE.

Questions:

1. The access drill found the customer in four stores and named two model
   versions trained on a snapshot containing them. Which of those answers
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
