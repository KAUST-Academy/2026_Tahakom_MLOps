#!/usr/bin/env bash
. "$(dirname "$0")/../lib.sh"
lab_begin C04.2 "GPU infrastructure delivery" labs/C04.2-gpu-infrastructure-delivery
require "namespace team-a" "C01.1 step 2.1" 'kubectl get ns team-a'
require "the course image" "setup.sh step 7" '[ -n "$COURSE_IMAGE" ]'
cleanup() { . "$TESTS/step.sh"; kubectl config set-context --current --namespace=default; kubectl -n team-a delete deploy good-server no-card-server --ignore-not-found; kubectl -n team-a delete pod good-pod tag-pod tagged --ignore-not-found; }

step 1 "GPU pool module: the solution validates" 600 <<'X'
(cd solution/terraform/modules/gpu-node-pool && terraform init -backend=false -input=false && terraform validate && trivy config . --severity HIGH,CRITICAL)
cp solution/terraform/modules/gpu-node-pool/main.tf starter/terraform/modules/gpu-node-pool/main.tf      # the five TODOs, solved
X
step 2 "Offline plan and scan" 900 needs=1 <<'X'
export TF_PLUGIN_CACHE_DIR=${TF_PLUGIN_CACHE_DIR:-$HOME/.terraform.d/plugin-cache}; mkdir -p "$TF_PLUGIN_CACHE_DIR"
(cd starter/terraform/plan-offline && terraform init -backend=false -input=false && terraform plan -no-color | tee ../../../plan.txt)
trivy config ../../platform/terraform > trivy.txt
python tools/record.py plan --plan-text plan.txt --trivy trivy.txt --offline; expect '^Plan:' plan.txt
X
manual 2b "Plan and apply on AWS" "no AWS account on this route"
step 3 "Admission rules" 300 <<'X'
kyverno test policies/tests
kubectl apply -f policies/; sleep 15
must_fail "digest|kyverno" kubectl -n team-a run tagged --image=nginx:latest \
  --overrides='{"spec":{"securityContext":{"runAsNonRoot":true,"runAsUser":10001,"seccompProfile":{"type":"RuntimeDefault"}},"containers":[{"name":"tagged","image":"nginx:latest","securityContext":{"allowPrivilegeEscalation":false,"capabilities":{"drop":["ALL"]}}}]}}'
kubectl apply -f policies/tests/resources.yaml 2>&1 | tee denials.txt || true
python tools/record.py admission --denials denials.txt; expect no-card-server denials.txt; expect denied denials.txt
X
step 4 "Sign, scan, verify, tamper" 2400 <<'X'
cd supply-chain; rm -f cosign.key cosign.pub
docker build -q -t $REGISTRY/mlops-labs:dev ../../.. && docker push -q $REGISTRY/mlops-labs:dev
REF=$REGISTRY/mlops-labs@$(crane digest $REGISTRY/mlops-labs:dev)
trivy image --severity CRITICAL --ignore-unfixed --exit-code 1 "$REF" | tee trivy-image.txt || fact "trivy: fixable CRITICAL findings in the course image"
trivy image --format cyclonedx --output sbom.cdx.json "$REF"
export COSIGN_PASSWORD=; cosign generate-key-pair
OFF=(--new-bundle-format=false --use-signing-config=false --tlog-upload=false)
cosign sign   --yes --key cosign.key "${OFF[@]}" "$REF"
cosign attest --yes --key cosign.key "${OFF[@]}" --type cyclonedx --predicate sbom.cdx.json "$REF"
VER=(--key cosign.pub --new-bundle-format=false --insecure-ignore-tlog)
cosign verify "${VER[@]}" "$REF" > verify.json
cosign verify-attestation "${VER[@]}" --type cyclonedx "$REF" > /dev/null && echo "SBOM attestation verified"
PLATFORM=linux/$(docker version -f '{{.Server.Arch}}'); echo tamper > t.txt && tar cf t.tar t.txt
crane append --platform $PLATFORM -b $REGISTRY/mlops-labs:dev -f t.tar -t $REGISTRY/mlops-labs:dev
TAMPER=0; cosign verify "${VER[@]}" $REGISTRY/mlops-labs:dev || TAMPER=$?
echo "tamper-exit=$TAMPER"; [ $TAMPER != 0 ]
python ../tools/record.py supply-chain --image "$REF" --trivy trivy-image.txt --sbom sbom.cdx.json --verify verify.json --tamper-exit $TAMPER
rm -f t.txt t.tar cosign.key
X
manual 4b "Keyless signing in GitHub Actions" "needs your GitHub fork"
step 5a "Model versions in the cluster MLflow" 300 <<'X'
cd ../..; bg mlflowpf kubectl -n mlops port-forward svc/mlflow 5000:5000; wait_http http://localhost:5000/health 60
MLFLOW_TRACKING_URI=http://localhost:5000 python scripts/seed_cluster_model.py --versions 2; stop mlflowpf
X
step 5 "Chart: lint, schema, install" 1200 needs=5a <<'X'
helm lint charts/intent-serving | tee lint.txt
helm template x charts/intent-serving --set image.digest=latest > schema_fail.txt 2>&1 && exit 1; cat schema_fail.txt
python tools/record.py chart --lint-log lint.txt --schema-failure-log schema_fail.txt
ct lint-and-install --config charts/ct.yaml --charts charts/intent-serving --check-version-increment=false \
  --helm-extra-set-args "--set=image.repository=${COURSE_IMAGE%@*} --set=image.digest=${COURSE_IMAGE#*@}"
X
step 6a "Argo CD delivers the release" 900 needs=5a <<'X'
export URL=$(../../platform/kind/git-server.sh | sed -n 's/^repoURL.*: //p'); echo "$URL"
sed -i "s#https://github.com/TEAM-ORG/TEAM-REPO.git#$URL#" argocd/project.yaml argocd/application.yaml
sed -i -e "s#repository: .*#repository: ${COURSE_IMAGE%@*}#" -e "s#digest: .*#digest: \"${COURSE_IMAGE#*@}\"#" deploy/serving/values-staging.yaml
cat deploy/serving/values-staging.yaml
git add -A && git commit -qm "values for staging" || true; ../../platform/kind/git-server.sh --push
kubectl create namespace team-a-staging --dry-run=client -o yaml | kubectl apply -f -
helm -n team-a-staging uninstall team-a-intent-staging 2> /dev/null || true
kubectl apply -f argocd/project.yaml -f argocd/application.yaml
kubectl config set-context --current --namespace=argocd
argocd app wait team-a-intent-staging --core --sync --health --timeout 600
X
step 6b "Self-heal" 300 needs=6a <<'X'
tools/selfheal_timer.sh team-a-staging team-a-intent-staging-intent | tee heal.txt
export SELF_HEAL_S=$(tail -1 heal.txt | jq .self_heal_seconds); fact "self-heal: $SELF_HEAL_S s"
X
step 6c "Bad release, then git revert" 1500 needs=6b <<'X'
P=../../platform/kind/git-server.sh; D="kubectl -n team-a-staging get deploy team-a-intent-staging-intent"
refresh() { kubectl -n argocd annotate applications.argoproj.io team-a-intent-staging argocd.argoproj.io/refresh=normal --overwrite; }     # look at git now, not in 3 min
sed -i 's/version: "1"/version: "999"/' deploy/serving/values-staging.yaml; git commit -qam "bad model version"; $P --push; refresh
for i in $(seq 1 60); do $D -o yaml | has '"999"' && break; sleep 5; done
sleep 45; kubectl -n team-a-staging get pods; [ "$($D -o jsonpath='{.status.availableReplicas}')" -ge 2 ]       # the old pods keep serving
git revert --no-edit HEAD; $P --push; refresh
for i in $(seq 1 60); do $D -o yaml | has '"999"' || break; sleep 5; done
argocd app wait team-a-intent-staging --core --sync --health --timeout 300
python tools/record.py gitops --app team-a-intent-staging --self-heal-seconds "$SELF_HEAL_S" --rollback-commit $(git rev-parse HEAD)
X
step 6d "Hand the release to Helm for the later labs" 600 needs=5a <<'X'
kubectl config set-context --current --namespace=default
kubectl -n argocd delete applications.argoproj.io team-a-intent-staging --ignore-not-found --timeout=200s
cd ../..; scripts/staging_release.sh
X
