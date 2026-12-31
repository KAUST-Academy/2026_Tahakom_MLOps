#!/usr/bin/env bash
# Tahakom MLOps course v6.4
# Step 2.4: apply each object that must be refused and record what happened.
# Output: denials.json (consumed by record_evidence.py denials)
set -uo pipefail
IMG="${1:?usage: denial_tests.sh <image@sha256:digest>}"
HERE="$(cd "$(dirname "$0")/.." && pwd)"
TMP=$(mktemp -d)
# Split the multi-document file with awk: BSD csplit (macOS) has no -z. Gives obj00..obj03.
sed "s#IMAGE_DIGEST#${IMG}#g" "$HERE/manifests/60-denied.yaml" |
  awk -v d="$TMP" '/^---$/ {n++; next} {print > sprintf("%s/obj%02d", d, n+0)}'
[[ -s "$TMP/obj03" ]] || { echo "could not split 60-denied.yaml into 4 objects in $TMP" >&2; exit 1; }
results=()
# add TEST DENIED OBSERVED [EXPECT_REFUSAL=true]: D4 documents a non-refusal (expect_refusal false).
add() { results+=("{\"test\":\"$1\",\"denied\":$2,\"expect_refusal\":${4:-true},\"observed\":$(printf '%s' "$3" | python3 -c 'import json,sys;print(json.dumps(sys.stdin.read()[:400]))')}"); }

# D1 over-quota: API server must reject
out=$(kubectl apply -f "$TMP/obj00" 2>&1); [[ "$out" == *"exceeded quota"* ]] && add D1-over-quota true "$out" || add D1-over-quota false "$out"
# D2 no toleration: accepted by API, must stay Pending with an untolerated-taint event
kubectl apply -f "$TMP/obj01" >/dev/null 2>&1; sleep 15
ev=$(kubectl -n team-b get events --field-selector involvedObject.name=deny-no-toleration -o jsonpath='{.items[*].message}')
phase=$(kubectl -n team-b get pod deny-no-toleration -o jsonpath='{.status.phase}')
[[ "$phase" == "Pending" && "$ev" == *"untolerated taint"* ]] && add D2-no-toleration true "$phase: $ev" || add D2-no-toleration false "$phase: $ev"
# D3 wrong queue: Job created but never admitted
kubectl apply -f "$TMP/obj02" >/dev/null 2>&1; sleep 10
wl=$(kubectl -n team-b get workloads -o jsonpath='{range .items[*]}{.metadata.name}{" "}{.status.conditions[*].message}{"\n"}{end}' | grep deny-wrong-queue)
susp=$(kubectl -n team-b get job deny-wrong-queue -o jsonpath='{.spec.suspend}')
[[ "$susp" == "true" ]] && add D3-wrong-queue true "suspend=$susp $wl" || add D3-wrong-queue false "suspend=$susp $wl"
# D4 limits quota on an extended resource: Kubernetes 1.34 accepts it and does not enforce it.
# Not a refusal: record what happened (expect_refusal=false) and the usage counter it shows.
out=$(kubectl apply -f "$TMP/obj03" 2>&1)
used=$(kubectl -n team-b get resourcequota deny-limits-quota -o jsonpath='{.status.used.limits\.nvidia\.com/gpu}' 2>/dev/null)
add D4-limits-quota false "accepted, never enforced (status.used=${used:-unset}): $out" false
kubectl -n team-b delete resourcequota deny-limits-quota --ignore-not-found >/dev/null
# D5 cross-tenant network: team-b client cannot reach the team-a web service
kubectl apply -f "$HERE/manifests/65-netcheck.yaml" >/dev/null
kubectl wait --for=condition=Ready pod/web pod/client -n team-a --timeout=120s >/dev/null
kubectl wait --for=condition=Ready pod/client -n team-b --timeout=120s >/dev/null
url=http://web.team-a.svc:8080
same=$(kubectl -n team-a exec client -- curl -s -m 5 -o /dev/null -w '%{http_code}' $url 2>/dev/null)
cross=$(kubectl -n team-b exec client -- curl -s -m 5 -o /dev/null -w '%{http_code}' $url 2>/dev/null)
[[ "$same" == "200" && "$cross" != "200" ]] && add D5-cross-tenant-network true "same-ns=$same cross-ns=${cross:-timeout}" \
  || add D5-cross-tenant-network false "same-ns=$same cross-ns=${cross:-timeout}"

(IFS=,; echo "[${results[*]}]") | python3 -m json.tool > denials.json
cat denials.json
kubectl -n team-b delete pod deny-no-toleration --ignore-not-found >/dev/null
kubectl -n team-b delete job deny-wrong-queue --ignore-not-found >/dev/null
kubectl -n team-a delete pod deny-over-quota --ignore-not-found >/dev/null
