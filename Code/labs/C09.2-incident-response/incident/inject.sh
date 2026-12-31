#!/usr/bin/env bash
# Tahakom MLOps course v6.4
# Instructor: inject a scenario into the staging release AND start the client traffic it needs
# (without requests there is nothing to fail: the burn rate is 0/0).
#   incident/inject.sh S3        # helm upgrade with scenarios/s3.yaml, start traffic, write the timeline entry
#   incident/inject.sh end       # remove the injection and the traffic
# Needs the C04.2 chart release (default: team-a-intent-staging in team-a-staging) and $COURSE_IMAGE.
# Run from labs/C09.2-incident-response. The pre-incident revision (for `helm rollback`) is printed.
set -euo pipefail
SC=${1:?S1|S2|S3|end}
REL=${RELEASE:-team-a-intent-staging}; NS=${NS:-team-a-staging}
CHART=${CHART:-../C04.2-gpu-infrastructure-delivery/charts/intent-serving}
FILE="scenarios/$(echo "$SC" | tr '[:upper:]' '[:lower:]').yaml"
[ -f "$FILE" ] || { echo "no $FILE (S4 and S5 are not Helm injections: see scenarios/README.md)" >&2; exit 2; }
if [ "$SC" != end ]; then
  echo "pre-incident revision: $(helm -n "$NS" history "$REL" --max 1 -o json | jq -r '.[0].revision')   (mitigate with: helm -n $NS rollback $REL <that number>)"
fi
helm -n "$NS" upgrade "$REL" "$CHART" --reuse-values -f "$FILE" --wait >/dev/null
kubectl -n "$NS" delete pod incload --ignore-not-found >/dev/null
if [ "$SC" = end ]; then
  echo "injection removed, traffic stopped"
else
  kubectl -n "$NS" run incload --image "${COURSE_IMAGE:?export COURSE_IMAGE}" --restart=Never --command -- sh -c \
    "cd /course/labs/C08.2-autoscaling-recovery && python tools/step_load.py --url http://$REL-intent.$NS --steps 20:3600 --out /tmp/load.csv" >/dev/null
  python incident/timeline.py inject --scenario "$SC" --by instructor
fi
