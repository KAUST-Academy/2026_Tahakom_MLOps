# Lab C04.1 - Gated Registry Release

**Day 4 - CI/CD for Machine Learning - 120 min + 30 min capstone thread**

A pull request is the only way a model reaches the registry. You put the
training and evaluation from Day 3 behind GitHub Actions: fast checks first,
then train and evaluate against the current `@champion` on the frozen test set,
a gate that can fail, and a registration job that waits for a human approval
and records who approved what.

| Route | Runner | MLflow |
|---|---|---|
| Cloud | GitHub-hosted runners (CPU training is ~1 min) | course MLflow exposed with basic auth (instructor provides URL and credentials) |
| Offline / restricted | `act` on your laptop, same workflow file | port-forwarded course MLflow, or local SQLite |

## Requirements and run times

No GPU, no cluster. Offline route: Docker and `act`. Tested on 31 December 2026: 46 vCPU, 98 GB RAM, Ubuntu 22.04.
Command time only, without reading:

| Step | Time |
|---|---|
| 0 local chain | 30 s |
| `act`, fast checks | 3 min the first time |
| `act`, red run and green run | 5 min |
| register and record | 5 s |

Steps 1-4 need your GitHub fork: not timed.

## Step 0 - Run the chain locally first (15 min)

```bash
cd labs/C04.1-gated-registry-release
python ci/train_candidate.py --out build/candidate
python ci/evaluate_vs_champion.py --candidate build/candidate --out build/eval.json --md build/eval.md
python ci/gate.py --eval build/eval.json --min-f1 0.95 ; echo "exit=$?"      # fails: exit 1
python ci/gate.py --eval build/eval.json                                      # passes
```

Read `build/eval.json`. Which two fields make this comparison valid across
pull requests? (`test_digest` and `champion.version`; on your first release
`champion` is `null` because nothing is `@champion` yet and this workflow never sets it.
Local runs tag `ci.run_url` as `local`.)

## Step 1 - Paths filter (15 min)

In your team fork:

```bash
mkdir -p .github/workflows
cp labs/C04.1-gated-registry-release/workflows/model-ci.yml .github/workflows/
git add .github/workflows/model-ci.yml && git commit -m "model CI" && git push
```

Set repository variables/secrets listed at the top of the workflow (a fork of a
team-org repo needs Actions enabled on its Actions tab; each job reinstalls CPU torch
with `uv`, so the first runs take a few minutes; CI uses Python 3.12, your venv 3.14). Push a
docs-only change (`README.md`): no run starts. Push a change under `src/`:
`fast-checks` runs. With a warm uv cache it finishes in under three minutes.

## Step 2 - A pull request that carries its own evidence (25 min)

Open a PR that changes `ci/params.yaml` (e.g. `dropout: 0.2`). Watch
`train-evaluate`: the PR gets a comment with the candidate's F1, CI, Arabic F1
and the delta against the champion.

## Step 3 - Make the gate fail on purpose (15 min)

Set the repository variable `MIN_F1` to `0.95` and re-run the PR checks. The
gate fails, the run is red, and `register` never starts. Keep this run's URL:
it is required evidence (and capstone M3 asks for "one deliberate red run that
stays in the history"). Set `MIN_F1` back to `0.85`.

## Step 4 - Approval and registration (25 min)

Create the environment `model-registry` (Settings > Environments) with yourself
as required reviewer. The workflow records the initiator separately. Use the linked run’s environment review to identify the approver. Merge the PR. On `main`, `register` waits for approval;
approve it; then check the registry:

```bash
python - <<'EOF'
from mlopslab.tracking import setup_mlflow
c = setup_mlflow("c04-ci").MlflowClient()
mv = c.get_model_version_by_alias("icop-intent", "challenger")
print(mv.version, mv.run_id, mv.tags)
EOF
RED_RUN="https://github.com/<you>/<repo>/actions/runs/<id>"      # the red run URL (a real one: placeholders are rejected)
GREEN_RUN="https://github.com/<you>/<repo>/actions/runs/<id>"    # the run that registered
python ci/record_ci.py --failed-run "$RED_RUN" --passed-run "$GREEN_RUN" --docs-only-run-skipped
```

Checkpoint questions:
- Why does `register` carry `environment:` while `train-evaluate` does not?
- Why is `champion` never set by this workflow? (Promotion is a release with its own gate: C10.1. `ci/promote.py` exists for that workflow, not for training.)
- What changes if the PR comes from a fork? (No secrets for fork PRs: the eval cannot reach MLflow. Use `pull_request_target` only with great care, or require maintainers to re-run.)

## Offline route with act

Prerequisites: Docker, `act` (not part of `make venv`: `brew install act`, or
https://github.com/nektos/act), and the workflow copied into `.github/workflows/` as in Step 1 (act reads it
from your working tree; no GitHub needed). Keep `-P ubuntu-24.04=catthehacker/ubuntu:act-24.04` on every act
command: the images offered by act's first-run prompt have no `ubuntu-24.04`, and act then skips both jobs
("Skipping unsupported platform") and exits 0. The first run pulls the image (0.5-1.5 GB). The container cannot see
the SQLite file, so serve MLflow on the host first (second terminal, in this folder with the venv active; stop it
with Ctrl-C):

```bash
mlflow server --backend-store-uri sqlite:///act-mlflow.db --host 0.0.0.0 --port 5000 \
  --allowed-hosts "localhost:*,127.0.0.1:*,host.docker.internal:*"
```

The server gets its own SQLite file. Runs logged through it keep their artifacts on the server
(`mlflow-artifacts:` URIs), which a local run on `../../mlflow.db` cannot open ("When an mlflow-artifacts URI was
supplied, the tracking URI must be a valid http or https URI"), so a shared file breaks Step 0 afterwards.
`--allowed-hosts` admits the container, which calls the server `host.docker.internal` (MLflow answers an unknown
host name with 403). On macOS port 5000 may be taken by the AirPlay Receiver: use `--port 5055` here and in the
`MLFLOW_TRACKING_URI` below.

act runs from the repository root (`-C ../..`), where `.github/` is. `train-evaluate` also runs `fast-checks`,
which it needs. `--artifact-server-path` gives `actions/upload-artifact` somewhere to write, `--var MIN_F1=0.95` is
Step 3's red run, and `--rm` removes the failed run's container. `--container-options` makes the host reachable under
that name on Linux too; without it the job retries for 20 minutes and then fails:

```bash
act -C ../.. pull_request -W .github/workflows/model-ci.yml -j fast-checks \
  -P ubuntu-24.04=catthehacker/ubuntu:act-24.04
act -C ../.. push -W .github/workflows/model-ci.yml -j train-evaluate -P ubuntu-24.04=catthehacker/ubuntu:act-24.04 \
  -s MLFLOW_TRACKING_URI=http://host.docker.internal:5000 --artifact-server-path /tmp/act-artifacts \
  --container-options "--add-host=host.docker.internal:host-gateway" \
  --var MIN_F1=0.95 --rm 2>&1 | tee act-red.log                       # the quality gate fails
act -C ../.. push -W .github/workflows/model-ci.yml -j train-evaluate -P ubuntu-24.04=catthehacker/ubuntu:act-24.04 \
  -s MLFLOW_TRACKING_URI=http://host.docker.internal:5000 --artifact-server-path /tmp/act-artifacts \
  --container-options "--add-host=host.docker.internal:host-gateway" \
  2>&1 | tee act-green.log
```

`act` cannot pause for environment approval: run `ci/register.py` by hand with
`--manual-approval` (the record then says no environment gate existed; it registers Step 0's local candidate),
and record the CI runs with their logs instead of URLs:

```bash
python ci/register.py --candidate build/candidate --eval build/eval.json --approved-by "${APPROVER:?Set APPROVER to the actual reviewer}" --manual-approval
python ci/record_ci.py --offline --failed-run "act log: act-red.log" --passed-run "act log: act-green.log"
```

## Evidence

`ci_runs`, `registration` in `evidence/C04.1/`.

## Capstone thread (30 min, M3)

This workflow is your capstone CI. Add your C02.2 suite as a data test in
`fast-checks` and the C03.2 acceptance rule as a second gate step.
