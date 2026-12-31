#!/usr/bin/env bash
# Tahakom MLOps course v6.4
# Bring up the C04.2 serving chart as release team-a-intent-staging, without Argo CD (kind / CPU route).
# C08.2, C09.2 and C10.1 expect it (or, for C10.1, just the namespace and the model versions).
#   export COURSE_IMAGE=REGISTRY/mlops-labs@sha256:...        # kind: localhost:5001/mlops-labs@sha256:...
#   scripts/staging_release.sh            # needs icop-intent v1 in the cluster MLflow, see seed_cluster_model.py
#   scripts/staging_release.sh --remove
# Run from the Code/ directory.
set -euo pipefail
NS=team-a-staging; REL=team-a-intent-staging
CH=labs/C04.2-gpu-infrastructure-delivery
if [ "${1:-}" = "--remove" ]; then helm -n "$NS" uninstall "$REL"; exit 0; fi
: "${COURSE_IMAGE:?export COURSE_IMAGE=REGISTRY/mlops-labs@sha256:...}"
kubectl create ns "$NS" --dry-run=client -o yaml | kubectl apply -f - >/dev/null
helm -n "$NS" upgrade --install "$REL" "$CH/charts/intent-serving" -f "$CH/deploy/serving/values-staging.yaml" \
  --set "image.repository=${COURSE_IMAGE%@*}" --set "image.digest=${COURSE_IMAGE#*@}" --wait --timeout 5m
kubectl -n "$NS" get pods
