#!/usr/bin/env bash
# Make the scaling metric disappear, watch KEDA's fallback, then restore it.
#   tools/break_metric.sh team-a-staging intent-model
set -euo pipefail
NS=${1:-team-a-staging}; SO=${2:-intent-model}
orig=$(kubectl -n "$NS" get scaledobject "$SO" -o jsonpath='{.spec.triggers[0].metadata.query}')
echo "breaking: query -> a metric that does not exist"
kubectl -n "$NS" patch scaledobject "$SO" --type=json -p \
  '[{"op":"replace","path":"/spec/triggers/0/metadata/query","value":"sum(intent_metric_that_does_not_exist)"}]'
for i in $(seq 1 12); do
  sleep 10
  echo "$(date +%T) replicas=$(kubectl -n "$NS" get deploy -l app.kubernetes.io/component=model-server -o jsonpath='{.items[0].spec.replicas}') \
fallback=$(kubectl -n "$NS" get scaledobject "$SO" -o jsonpath="{.status.conditions[?(@.type=='Fallback')].status}")"
done
echo "restoring the query"
kubectl -n "$NS" patch scaledobject "$SO" --type=json -p "[{\"op\":\"replace\",\"path\":\"/spec/triggers/0/metadata/query\",\"value\":\"$orig\"}]"
sleep 60
echo "$(date +%T) after restore: fallback=$(kubectl -n "$NS" get scaledobject "$SO" -o jsonpath="{.status.conditions[?(@.type=='Fallback')].status}")"
