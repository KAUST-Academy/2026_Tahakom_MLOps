#!/usr/bin/env bash
. "$(dirname "$0")/../lib.sh"
lab_begin C09.2 "SLO incident response" labs/C09.2-incident-response
cleanup() { . "$TESTS/step.sh"; kubectl -n team-a-staging delete pod incload --ignore-not-found; }

step 1 "Predictions" 60 <<'X'
python incident/predict_alert.py --error-rate 0.10 --duration-min 20
python incident/predict_alert.py --error-rate 0.50 --duration-min 15 | tee p.log
python incident/predict_alert.py --error-rate 0.10 --duration-min 90
X
require "the staging release" "C04.2 step 6d" 'kubectl -n team-a-staging get deploy team-a-intent-staging-intent'

step 2 "Alerts and the incident log" 500 <<'X'
kubectl apply -f alerts/slo-alerts.yaml; kubectl create ns observability --dry-run=client -o yaml | kubectl apply -f -
sed "s#COURSE_IMAGE#$COURSE_IMAGE#" incident/incident-log.yaml | kubectl apply -f -
kubectl -n observability rollout status deploy/incident-log --timeout=300s
bg prom kubectl -n monitoring port-forward svc/kps-kube-prometheus-stack-prometheus 9090; wait_http http://localhost:9090/-/ready 60
for i in $(seq 1 24); do curl -s localhost:9090/api/v1/rules | has IntentErrorBudgetBurnFast && exit 0; sleep 10; done; echo "error: Prometheus did not load the alerts"; exit 1
X
step 3 "Scenario S3: inject, page, roll back" 2400 needs=2 <<'X'
export INCIDENT_LOG=$PWD/incident.jsonl; rm -f $INCIDENT_LOG; kubectl -n observability rollout restart deploy/incident-log; kubectl -n observability rollout status deploy/incident-log
incident/inject.sh S3 | tee i.log; REV=$(sed -n 's/^pre-incident revision: \([0-9]*\).*/\1/p' i.log)
A=; for i in $(seq 1 90); do
  A=$(curl -s localhost:9090/api/v1/alerts | jq -r '[.data.alerts[] | select(.state=="firing" and (.labels.alertname | startswith("IntentErrorBudget")))][0].labels.alertname // empty'); [ -n "$A" ] && break; sleep 10; done
[ -n "$A" ] || { echo "error: no burn-rate alert after 15 min"; curl -s localhost:9090/api/v1/alerts | jq -c '.data.alerts[] | [.labels.alertname, .state]'; exit 1; }
python incident/timeline.py alert --name "$A"; python incident/timeline.py declare --sev 2 --by IC
python incident/timeline.py note --text "burn-rate alert after the injection, error ratio near 50 %"
helm -n team-a-staging rollback team-a-intent-staging "$REV" --wait; python incident/timeline.py mitigate --action "helm rollback team-a-intent-staging $REV" --by SME
for i in $(seq 1 60); do curl -s localhost:9090/api/v1/alerts | jq -e --arg a "$A" '[.data.alerts[] | select(.state=="firing" and .labels.alertname==$a)] | length == 0' > /dev/null && break; sleep 10; done
python incident/timeline.py resolve --by IC; python incident/timeline.py summary --record | tee s.log
fact "$A: $(jq -c '{mttd_min,mttm_min,time_to_resolve_min}' s.log)"
kubectl -n observability exec deploy/incident-log -- cat /data/incident.jsonl | tee w.log; expect IntentErrorBudget w.log
incident/inject.sh end
X
step 4 "Postmortem record" 60 needs=3 <<'X'
python - <<'P'
t = open("incident/postmortem_template.md").read()
t = t.replace("Who was affected,", "Automated test run, no users.\nWho was affected,", 1).replace("| | | | |", "| automated run | detect | test | - |", 1)
open("postmortem.md", "w").write(t)
P
python incident/record_postmortem.py --file postmortem.md
X
manual 5 "Team roles and debrief" "done by people"
