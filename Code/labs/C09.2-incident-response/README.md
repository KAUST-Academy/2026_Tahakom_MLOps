# Lab C09.2 - SLO Incident Response

**Day 9 - AI Observability and Production Reliability - 120 min + 30 min capstone thread**

You state an error budget, predict when the burn-rate alert will fire for a
given failure, then live through it: the instructor injects one of five
scenarios, your team of three (IC, scribe, SME) declares, mitigates within 15
minutes with pre-approved switches only, verifies recovery against the SLO and
writes a blameless postmortem. The debrief compares MTTD and MTTM across teams
and asks which alerts helped, which were noise and which were missing.

| Route | Signals | Injection |
|---|---|---|
| Cluster | kube-prometheus-stack + `alerts/slo-alerts.yaml`, Alertmanager to `incident-log` | Helm values of the serving release (`server.inject.*`) |
| CPU / tabletop | the predictor and the timeline tool; scenario cards played as a tabletop exercise | described on the cards |

## Step 1 - Predict before you inject (20 min)

```bash
cd labs/C09.2-incident-response
cat alerts/slo-alerts.yaml
python incident/predict_alert.py --error-rate 0.10 --duration-min 20
python incident/predict_alert.py --error-rate 0.50 --duration-min 15
python incident/predict_alert.py --error-rate 0.10 --duration-min 90
```

Explain each result before running the next. A 20-minute outage at 10 % errors
does not page: it spends under 1 % of the 28-day budget. Is that the right
behaviour? At 50 % the page fires around minute 8 and clears about four minutes
after the fault ends (the 5-minute window). Write your predictions down: they
are compared with reality in Step 3.

## Step 2 - Wire the alerts (15 min, cluster)

Prerequisites: the staging release `team-a-intent-staging` in `team-a-staging` (C04.2 Step 6; without Argo CD,
from `Code/`: `export COURSE_IMAGE=...@sha256:...; scripts/staging_release.sh`, which needs `icop-intent` v1 in the
cluster MLflow: `scripts/seed_cluster_model.py`, see C10.1 Step 2) and `$COURSE_IMAGE` exported.
This lab changes the release with Helm (`helm upgrade`, `helm rollback`), and Argo CD would undo that within
seconds. If C04.2's Argo CD Application created it, hand it to Helm first, while Argo CD still runs:
`kubectl -n argocd delete applications.argoproj.io team-a-intent-staging` (Argo CD removes its objects), then
`scripts/staging_release.sh` from `Code/` (the same release, owned by Helm).

```bash
cd labs/C09.2-incident-response
kubectl apply -f alerts/slo-alerts.yaml
kubectl create ns observability --dry-run=client -o yaml | kubectl apply -f -
sed "s#COURSE_IMAGE#$COURSE_IMAGE#" incident/incident-log.yaml | kubectl apply -f -
kubectl -n monitoring port-forward svc/kps-kube-prometheus-stack-alertmanager 9093 &    # stop later: kill %1
```

The Alertmanager route in `platform/helm-values/kube-prometheus-stack.yaml`
sends the course alerts (`service=icop-intent` or `gpu-platform`) to `incident-log`
and `ModelInputDrift` to the CT webhook; everything else (the platform's own alerts,
many of which fire permanently on kind) goes to a null receiver. Prometheus loads
the rules after about 1.5 minutes. The in-cluster `incident-log` keeps its own file:
read it with `kubectl -n observability exec deploy/incident-log -- cat /data/incident.jsonl`
and have the scribe record the first alert with `timeline.py alert --name ...`, so that
the local timeline knows when it fired.

Instructor, before the incident: send steady background traffic for 60 minutes or more
(`incident/inject.sh` starts it with the scenario; run `incident/inject.sh end` early to
get a quiet baseline, or start any load) and none of C08.2's load in the hour before. The
predictor assumes a long history of steady traffic: on a fresh cluster the 1 h window is
short and the slow-burn ticket fires early (about 5 minutes), and a leftover load test
dilutes the ratio so the page comes later than predicted. Both are good debrief material:
why did reality differ from the prediction?

## Step 3 - The incident (45 min)

Read `scenarios/README.md` (first five minutes, pre-approved switches). Draw a
card. The instructor injects with `incident/inject.sh Sx` (S1-S3: it runs the `helm upgrade` of the
card, starts the client traffic the burn rate needs and writes the timeline entry; `incident/inject.sh end`
removes both). `timeline.py inject` alone only writes the entry.

```bash
export INCIDENT_LOG=incident.jsonl
python incident/timeline.py declare --sev 2 --by IC
python incident/timeline.py note --text "<what you see>"
python incident/timeline.py mitigate --action "helm rollback team-a-intent-staging <revision>" --by SME
python incident/timeline.py resolve --by IC
python incident/timeline.py summary --record
```

Without Argo CD on kind, the "roll back" switch is `helm -n team-a-staging rollback team-a-intent-staging <revision>`
(`inject.sh` prints the revision). `summary` takes MTTD from the earlier of the first alert and the declaration.
`incident.jsonl` and `postmortem.md` are written here: do not commit them.

Rules: mitigate first, diagnose later; only the pre-approved switches; every
action goes into the timeline as it happens.

## Step 4 - Postmortem and debrief (35 min)

```bash
cp incident/postmortem_template.md postmortem.md && ${EDITOR:-nano} postmortem.md
python incident/record_postmortem.py --file postmortem.md
make -C ../.. evidence-check LAB=C09.2
```

Debrief questions: which scenario had the worst MTTD and what alert would have
fixed it? Which mitigation would have failed if N-1 had not been kept warm?
What is the difference between the root cause and the contributing factors in
your scenario? S4 (cost) is usually detected late or not at all: most cohorts
finish with one cost alert added and two noisy alerts deleted.

## Evidence

`incident`, `postmortem` in `evidence/C09.2/`.

## Capstone thread (30 min, M5)

M5: "the burn-rate alert fires and clears under injected errors". Run S3 against
your capstone release and keep the timeline and the Alertmanager history.
