#!/usr/bin/env bash
# Tahakom MLOps course v6.6
# Measure Argo CD self-heal: change replicas by hand, time until git state returns.
#   tools/selfheal_timer.sh team-a-staging team-a-intent-staging-intent
set -euo pipefail
NS=${1:-team-a-staging}; DEPLOY=${2:-team-a-intent-staging-intent}
want=$(kubectl -n "$NS" get deploy "$DEPLOY" -o jsonpath='{.spec.replicas}')
kubectl -n "$NS" scale deploy "$DEPLOY" --replicas=$((want + 3)) >/dev/null
start=$(date +%s)
echo "drifted replicas $want -> $((want + 3)); waiting for Argo CD to restore $want ..."
until [[ "$(kubectl -n "$NS" get deploy "$DEPLOY" -o jsonpath='{.spec.replicas}')" == "$want" ]]; do sleep 2; done
echo "{\"self_heal_seconds\": $(( $(date +%s) - start )), \"replicas\": $want}"
