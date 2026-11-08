# Lab C04.2 - GPU Infrastructure Delivery

**Day 4 - CI/CD for Machine Learning - 120 min + 30 min capstone thread**

Infrastructure and serving change only through reviewed code. You complete a
Terraform module for the GPU node pool, plan it on a pull request with locked
remote state and a misconfiguration scan, enforce two admission rules with
Kyverno, deliver the serving chart with Argo CD, watch self-heal revert a manual
edit, and roll back with `git revert`.

| Route | Terraform | Kyverno, Helm, Argo CD |
|---|---|---|
| Cloud | plan against the team sandbox account (read-only OIDC role), apply via the `infra` environment | team EKS cluster |
| CPU | `terraform init -backend=false && terraform validate`, scan, read the instructor's plan | kind cluster |

Tools: `terraform` 1.10+ (or OpenTofu), `trivy`, `cosign` v3, `crane`, `helm` 3, `kyverno` CLI, `argocd` CLI, `ct`.

## Step 1 - Write the GPU pool module (20 min)

```bash
cd labs/C04.2-gpu-infrastructure-delivery/starter/terraform/modules/gpu-node-pool
$EDITOR main.tf        # five TODOs
terraform init -backend=false && terraform validate
trivy config . --severity HIGH,CRITICAL
```

Compare with `solution/` only after your team has reviewed your version. Why is
`desired_size` in `ignore_changes`? (After creation the autoscaler, or you
parking the pool at zero, owns it; otherwise every apply fights it.)

## Step 2 - Plan on a pull request, never apply from one (20 min)

Copy `workflows/iac.yml` to `.github/workflows/`. Ask the instructor for the
two role ARNs (`TF_PLAN_ROLE_ARN` read-only, `TF_APPLY_ROLE_ARN`) and set them
as repository variables. Open a PR that changes `gpu_max` in your `team.tfvars`.

- the plan is posted on the PR; read it: what will change, what would be replaced?
- the PR job has no apply step and its role cannot write
- state lives in S3 with native locking (`use_lockfile = true`): start two plans at once and read the lock message

```bash
gh run view --log | sed -n '/terraform plan/,/Plan:/p' > plan.txt
trivy config platform/terraform > trivy.txt
python tools/record.py plan --plan-text plan.txt --trivy trivy.txt
```

## Step 3 - Admission rules that CI cannot bypass (20 min)

```bash
kyverno test policies/tests                          # offline: 6 expectations
kubectl apply -f policies/
kubectl -n team-a run tagged --image=nginx:latest    # denied: tag, not digest
kubectl apply -f policies/tests/resources.yaml 2>&1 | tee denials.txt   # no-card-server denied
python tools/record.py admission --denials denials.txt
```

What did admission protect that CI could not? (Anything applied without CI:
`kubectl` from a laptop, another pipeline, a compromised token.)

## Step 4 - Sign, scan and verify the image (20 min)

The digest policy proves *which* image runs; it does not prove *who built it*
or *what is inside*. `workflows/image.yml` builds the course image once, fails
on fixable CRITICAL vulnerabilities (Trivy), produces a CycloneDX SBOM, signs
the digest keyless with the workflow's GitHub identity (cosign) and attests the
SBOM. `policies/verify-image-signature.yaml` admits only images signed by that
workflow on `main`.

```bash
cp workflows/image.yml ../../.github/workflows/            # team fork; replace TEAM-ORG/TEAM-REPO in the policy
# after the workflow ran on main:
GH_REPO=team-org/team-repo                   # your fork
REF="ghcr.io/$GH_REPO/mlops-labs@$DIGEST"     # DIGEST: from the run summary
cosign verify --new-bundle-format=false "$REF" \
  --certificate-identity "https://github.com/$GH_REPO/.github/workflows/image.yml@refs/heads/main" \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com > verify.json
kubectl apply -f policies/verify-image-signature.yaml
UNSIGNED="ghcr.io/$GH_REPO/mlops-labs@$LAPTOP_DIGEST"   # pushed from your laptop, not by the workflow
cosign verify --new-bundle-format=false "$UNSIGNED" --certificate-identity-regexp '.*' \
  --certificate-oidc-issuer-regexp '.*' >/dev/null 2>&1; TAMPER=$?            # non-zero: no signature
kubectl -n team-a run unsigned --image="$UNSIGNED" 2>&1 | tee denial.txt      # denied by admission
gh run download --name "supply-chain-$(git rev-parse HEAD)"       # sbom.cdx.json
trivy image --severity CRITICAL --ignore-unfixed "$REF" > trivy-image.txt
python tools/record.py supply-chain --image "$REF" --trivy trivy-image.txt --sbom sbom.cdx.json \
  --verify verify.json --tamper-exit $TAMPER --admission-denial denial.txt
```

CPU / offline route: `supply-chain/README.md` runs the same chain with a key
pair and a local registry, plus a tamper test and model-file signing.

Why `--ignore-unfixed`? (A CVE with no fixed version cannot be fixed by
rebuilding; it goes to the risk register with an owner and a review date.)
What does the signature add that the digest does not? (Who produced the bytes,
from which workflow and branch, logged in a transparency log.)

## Step 5 - Chart with a schema (15 min)

```bash
helm lint charts/intent-serving | tee lint.txt
helm template x charts/intent-serving --set image.digest=latest 2>&1 | tee schema_fail.txt   # schema rejects it
ct lint-and-install --config charts/ct.yaml                                                   # kind or team cluster
python tools/record.py chart --lint-log lint.txt --schema-failure-log schema_fail.txt
```

## Step 6 - GitOps, drift and rollback (25 min)

Edit `deploy/serving/values-staging.yaml`: your registry, the course image
digest, and `model.version` = the version C04.1 registered. Replace
`TEAM-ORG/TEAM-REPO` in `argocd/*.yaml`. Commit, then:

```bash
kubectl apply -f argocd/project.yaml -f argocd/application.yaml
argocd app wait team-a-intent-staging --health --timeout 300
tools/selfheal_timer.sh team-a-staging team-a-intent-staging-intent    # about 2-3 min
```

Why minutes, not seconds? (Argo CD compares on its reconciliation interval,
default 180 s, unless a webhook or a watch event triggers it sooner.)

Now release a "bad" change: bump `model.version` to a version that does not
exist, push, watch the init container fail and the old ReplicaSet keep serving
(`maxUnavailable: 0`). Roll back without touching the cluster:

```bash
git revert --no-edit HEAD && git push
python tools/record.py gitops --app team-a-intent-staging --self-heal-seconds "$SELF_HEAL_S" --rollback-commit $(git rev-parse HEAD)
make -C ../.. evidence-check LAB=C04.2
```

## Evidence

`iac_plan`, `admission`, `supply_chain`, `chart`, `gitops` in `evidence/C04.2/`.

## Capstone thread (30 min, M3)

Your deploy repository is `deploy/` plus the Argo CD Application. Capstone M3
asks for "controlled IaC and GitOps deployment": the plan comment, a denial,
the self-heal and the revert are that evidence.

## Troubleshooting

- `terraform validate` cannot download providers: on the CPU route use the instructor's provider mirror (`TF_CLI_CONFIG_FILE=platform/terraform/mirror.tfrc`) or validate in CI.
- Argo CD `ComparisonError ... values file outside repository`: the value file must be inside the same repo; check the relative path.
- Kyverno blocks the helm test pod: it must also use the image digest (the chart does).
