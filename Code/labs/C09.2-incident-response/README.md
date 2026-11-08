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

```bash
kubectl apply -f alerts/slo-alerts.yaml
sed "s#COURSE_IMAGE#$COURSE_IMAGE#" incident/incident-log.yaml | kubectl apply -f -
kubectl -n monitoring port-forward svc/kps-kube-prometheus-stack-alertmanager 9093 &
```

The Alertmanager route in `platform/helm-values/kube-prometheus-stack.yaml`
sends pages to `incident-log` and `ModelInputDrift` to the CT webhook.

## Step 3 - The incident (45 min)

Read `scenarios/README.md` (first five minutes, pre-approved switches). Draw a
card. The instructor injects with `incident/timeline.py inject --scenario Sx`.

```bash
export INCIDENT_LOG=incident.jsonl
python incident/timeline.py declare --sev 2 --by "$IC"
python incident/timeline.py note --text "<what you see>"
python incident/timeline.py mitigate --action "$ACTION" --by "$SME"
python incident/timeline.py resolve --by "$IC"
python incident/timeline.py summary --record
```

Rules: mitigate first, diagnose later; only the pre-approved switches; every
action goes into the timeline as it happens.

## Step 4 - Postmortem and debrief (35 min)

```bash
cp incident/postmortem_template.md postmortem.md && $EDITOR postmortem.md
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
