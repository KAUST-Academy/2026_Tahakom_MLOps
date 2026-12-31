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
| CPU | `terraform init -backend=false && terraform validate`, scan, an offline plan (`starter/terraform/plan-offline`) | kind cluster |

Tools: `terraform` 1.10+ (or OpenTofu), `trivy`, `cosign` v3, `crane`, `helm` 3, `kyverno` CLI, `argocd` CLI,
`ct` (chart-testing; `brew install chart-testing` also installs the config files it needs; from the release
tarball, copy them yourself: `mkdir -p ~/.ct && cp etc/chart_schema.yaml etc/lintconf.yaml ~/.ct/`) and `pip install yamale`.
Match the platform: `kyverno` v1.18.x and `argocd` v3.5.x (`platform/versions.env`).
Prerequisites from earlier labs: namespace `team-a` (C01.1 `00-namespaces.yaml`), and for Steps 5-6 the model
`icop-intent` registered in the *cluster's* MLflow (C04.1; see Step 6). CPU route: `export REGISTRY=localhost:5001`
after `platform/kind/local-registry.sh`. Run the shell blocks in bash or zsh; `supply-chain/README.md` uses arrays for both.

## Requirements and run times

No GPU. The cluster needs `platform/bootstrap.sh` with `kyverno`, `argocd` and `shared` (MLflow), and `COURSE_IMAGE` (C02.1 Step 3).

Tested on 31 December 2026: 46 vCPU, 98 GB RAM, Ubuntu 22.04, a kind cluster, the CPU / offline route.
Command time only, without reading:

| Step | Time |
|---|---|
| 1 validate and scan | 15 s |
| 2 offline plan and scan | 15 s |
| 3 admission rules | 20 s |
| 4 sign, scan, verify, tamper | 4 min |
| 5 chart | 30 s |
| 6 first delivery | 30 s |
| 6 self-heal | 3-7 s |
| 6 bad release and revert | 10 min; 1 min with the refresh command of Step 6 |

Not tested there: the plan and apply on AWS, and the keyless signing in GitHub Actions.

## Team configuration before applying resources

In your team fork, set the signer workflow subject and lowercase GHCR image pattern in
`policies/verify-image-signature.yaml`. Set the same team repository in both Argo CD
files. In `deploy/serving/values-staging.yaml`, set the image repository, the verified
SHA-256 digest and the model card URL. Review and push the configuration before sync.
Wait for the application to be synced and healthy before timing self-healing.

## Step 1 - Write the GPU pool module (20 min)

```bash
cd labs/C04.2-gpu-infrastructure-delivery/starter/terraform/modules/gpu-node-pool
$EDITOR main.tf        # five TODOs
terraform init -backend=false && terraform validate
trivy config . --severity HIGH,CRITICAL
```

The solution checks GPU family prefixes. Confirm the full instance type and its availability in the target region separately. Compare with `solution/` only after your team has reviewed your version. Why is
`desired_size` in `ignore_changes`? (After creation the autoscaler, or you
parking the pool at zero, owns it; otherwise every apply fights it.)

## Step 2 - Plan on a pull request, never apply from one (20 min)

Copy `workflows/iac.yml` to `.github/workflows/`. Ask the instructor for the
two role ARNs (`TF_PLAN_ROLE_ARN` read-only, `TF_APPLY_ROLE_ARN`) and set them
as repository variables. Open a PR that changes `gpu_max` in your `team.tfvars`.
CPU route (no fork, no AWS account): plan your module offline instead, then scan it.

```bash
export TF_PLUGIN_CACHE_DIR=${TF_PLUGIN_CACHE_DIR:-$HOME/.terraform.d/plugin-cache}; mkdir -p "$TF_PLUGIN_CACHE_DIR"
(cd starter/terraform/plan-offline && terraform init -backend=false && terraform plan -no-color | tee ../../../plan.txt)
trivy config ../../platform/terraform > trivy.txt           # findings in third-party modules: list them, ignore with a reason
python tools/record.py plan --plan-text plan.txt --trivy trivy.txt --offline    # labelled demonstrated-offline-plan
```


- the plan is posted on the PR; read it: what will change, what would be replaced?
- the PR job has no apply step and its role cannot write
- state lives in S3 with native locking (`use_lockfile = true`): start two plans at once and read the lock message

```bash
gh run view --log | sed -n '/terraform plan/,/Plan:/p' > plan.txt
trivy config ../../platform/terraform > trivy.txt         # path is relative to this lab folder
python tools/record.py plan --plan-text plan.txt --trivy trivy.txt
```
The scan reports findings in the upstream `terraform-aws-modules` EKS/VPC modules (2 CRITICAL and 3 MEDIUM in December 2026;
the count moves as Trivy's checks are updated).
Those are not yours to fix: list them in `.trivyignore` with an owner and a review date, or record them as accepted risk.

## Step 3 - Admission rules that CI cannot bypass (20 min)

```bash
kyverno test policies/tests                          # offline: 6 expectations
kubectl apply -f policies/
kubectl -n team-a run tagged --image=nginx:latest \
  --overrides='{"spec":{"securityContext":{"runAsNonRoot":true,"runAsUser":10001,"seccompProfile":{"type":"RuntimeDefault"}},"containers":[{"name":"tagged","image":"nginx:latest","securityContext":{"allowPrivilegeEscalation":false,"capabilities":{"drop":["ALL"]}}}]}}'
#   denied by Kyverno: tag, not digest. (Without the --overrides, Pod Security `restricted` refuses it first.)
kubectl apply -f policies/tests/resources.yaml 2>&1 | tee denials.txt   # no-card-server denied; the tag pod too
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
# kind or team cluster. Needs the course image (COURSE_IMAGE from C02.1) and the model from Step 6's note in the
# cluster MLflow; --charts avoids the git-branch detection (a fresh copy has no origin/main).
ct lint-and-install --config charts/ct.yaml --charts charts/intent-serving --check-version-increment=false \
  --helm-extra-set-args "--set=image.repository=${COURSE_IMAGE%@*} --set=image.digest=${COURSE_IMAGE#*@}"
# no cluster model yet: lint only      ct lint --config charts/ct.yaml --charts charts/intent-serving --check-version-increment=false
python tools/record.py chart --lint-log lint.txt --schema-failure-log schema_fail.txt
```

## Step 6 - GitOps, drift and rollback (25 min)

Edit `deploy/serving/values-staging.yaml`: your registry, the course image
digest, and `model.version` = the version C04.1 registered. Replace
`TEAM-ORG/TEAM-REPO` in `argocd/*.yaml`. Commit.

The chart's `fetch-model` init container needs `icop-intent` version N, with the tag `onnx.digest`, in the
**cluster's** MLflow (`mlflow.mlops.svc:5000`), not the laptop's. If C04.1 registered it elsewhere, register it
there too (MLflow 3: `MlflowClient().create_model_version(name, source, run_id)`; `register_model("runs:/..")` fails
on a logged model).

CPU route, no GitHub fork: Argo CD needs a Git URL it can reach from inside the cluster. Serve your copy of the
code from a throwaway git server on the kind network and point `repoURL` at it. The Application's `path` starts at
`labs/`, so the repository is the `Code` folder; the first line makes it one if it is not yet (Code.zip has no git history):

```bash
(cd ../.. && git rev-parse --git-dir >/dev/null 2>&1 || { git init -q -b main && git config user.email "$(whoami)@course.local" && git config user.name "$(whoami)" && git add -A && git commit -qm "course code"; })
../../platform/kind/git-server.sh               # prints the repoURL, e.g. git://course-git/team-repo.git
# in argocd/project.yaml and argocd/application.yaml: repoURL / sourceRepos = that URL (no TEAM-ORG)
git add -A && git commit -m "values for staging" && ../../platform/kind/git-server.sh --push   # push after each commit
```

Argo CD's in-cluster controller needs about 750 MB once it manages an application. On a 16 GB laptop with the full
CPU platform that exhausts the Docker VM (API server restarts): either give Docker 12 GB or more, or free memory
first with `kubectl -n kubeflow scale deploy --all --replicas=0; kubectl -n kafka scale deploy --all --replicas=0`.

```bash
# Namespaces belong to the platform: the team project allows no cluster-scoped objects, so Argo CD may not create one.
kubectl create namespace team-a-staging --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f argocd/project.yaml -f argocd/application.yaml
kubectl config set-context --current --namespace=argocd    # lets the argocd CLI talk to the cluster directly
argocd app wait team-a-intent-staging --core --sync --health --timeout 300   # --health alone passes before the first sync
tools/selfheal_timer.sh team-a-staging team-a-intent-staging-intent    # a few seconds (2 s in the dry run)
```

Why seconds for drift, when a new commit below takes up to 3 minutes to deploy? (Argo CD watches the
objects it manages, so a manual edit triggers a comparison at once. Git is polled every 180 s unless a
webhook calls Argo CD.) To skip a wait below, ask for a comparison after the push:
`kubectl -n argocd annotate applications.argoproj.io team-a-intent-staging argocd.argoproj.io/refresh=normal --overwrite`.

Now release a "bad" change: bump `model.version` to a version that does not
exist, commit and push (CPU route: `../../platform/kind/git-server.sh --push`), watch the init container fail
and the old ReplicaSet keep serving (`maxUnavailable: 0`). Roll back without touching the cluster:

```bash
git revert --no-edit HEAD && git push              # CPU route: git revert --no-edit HEAD && ../../platform/kind/git-server.sh --push
python tools/record.py gitops --app team-a-intent-staging --self-heal-seconds "$SELF_HEAL_S" --rollback-commit $(git rev-parse HEAD)
make -C ../.. evidence-check LAB=C04.2
kubectl config set-context --current --namespace=default   # undo the namespace switch above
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
- Argo CD `resource :Namespace is not permitted in project team-a`: create `team-a-staging` first (Step 6). Argo CD does not
  retry a failed automated sync of the same commit: run `argocd app sync team-a-intent-staging --core` or push a new commit.
- Argo CD `repository contains out-of-bounds symlinks`: a symlink in the repository points outside it (a symlinked `.venv`
  committed by `git add -A`): `git rm --cached` it and push again.
- `ct`: `chart_schema.yaml neither specified nor found`: install ct with Homebrew (config files included), or copy the release tarball's `etc/chart_schema.yaml` and `etc/lintconf.yaml` to `~/.ct/`; `yamale not found`: `pip install yamale`.
- `argocd app wait`: `server address unspecified`: use `--core` (and the namespace switch above) or `argocd login` through a port-forward.
- `kyverno-reports-controller requires permissions ... InferenceService` warning on apply: harmless here (it only affects Kyverno background reports for KServe objects).
- Kyverno blocks the helm test pod: it must also use the image digest (the chart does).
