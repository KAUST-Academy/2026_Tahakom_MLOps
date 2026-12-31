#!/usr/bin/env bash
. "$(dirname "$0")/../lib.sh"
lab_begin C04.1 "Gated registry release" labs/C04.1-gated-registry-release
require "the Python environment" "setup.sh step 5" '[ -x .venv/bin/python ] && [ -f data/fixtures/train.parquet ]'

step 0 "Train, evaluate, gate" 600 <<'X'
python ci/train_candidate.py --out build/candidate
python ci/evaluate_vs_champion.py --candidate build/candidate --out build/eval.json --md build/eval.md
must_fail "" python ci/gate.py --eval build/eval.json --min-f1 0.95
python ci/gate.py --eval build/eval.json
X
manual 1-4 "Pull request, red run, approval on GitHub" "needs your GitHub fork; act runs the same workflow below"
step 5a "act: fast checks" 2400 <<'X'
cd ../..; mkdir -p .github/workflows; cp labs/C04.1-gated-registry-release/workflows/model-ci.yml .github/workflows/
git add .github && git commit -qm "model CI" || true
act -C . pull_request -W .github/workflows/model-ci.yml -j fast-checks -P ubuntu-24.04=catthehacker/ubuntu:act-24.04
X
step 5b "act: red run, as in the README" 2400 known="host.docker.internal may not exist in act's container on Linux" <<'X'
rm -f act-mlflow.db
bg mlflow mlflow server --backend-store-uri sqlite:///act-mlflow.db --host 0.0.0.0 --port 5000 --allowed-hosts "localhost:*,127.0.0.1:*,host.docker.internal:*"
wait_http http://localhost:5000/health 90
act -C ../.. push -W .github/workflows/model-ci.yml -j train-evaluate -P ubuntu-24.04=catthehacker/ubuntu:act-24.04 \
  -s MLFLOW_TRACKING_URI=http://host.docker.internal:5000 --artifact-server-path /tmp/act-artifacts --var MIN_F1=0.95 --rm > act-red.log 2>&1 && { tail -40 act-red.log; exit 1; }
tail -40 act-red.log; expect 'quality gate' act-red.log; expect 'Success - Main evaluate' act-red.log
X
step 5c "act: red and green, with the host name added" 3600 <<'X'
curl -sf localhost:5000/health > /dev/null || { bg mlflow mlflow server --backend-store-uri sqlite:///act-mlflow.db --host 0.0.0.0 --port 5000 --allowed-hosts "localhost:*,127.0.0.1:*,host.docker.internal:*"; wait_http http://localhost:5000/health 90; }
A="act -C ../.. push -W .github/workflows/model-ci.yml -j train-evaluate -P ubuntu-24.04=catthehacker/ubuntu:act-24.04 -s MLFLOW_TRACKING_URI=http://host.docker.internal:5000 --artifact-server-path /tmp/act-artifacts"
$A --container-options "--add-host=host.docker.internal:host-gateway" --var MIN_F1=0.95 --rm > act-red.log 2>&1 && { tail -40 act-red.log; exit 1; }
tail -15 act-red.log; expect 'Success - Main evaluate' act-red.log
$A --container-options "--add-host=host.docker.internal:host-gateway" > act-green.log 2>&1 || { tail -60 act-green.log; exit 1; }
tail -5 act-green.log
X
step 6 "Register by hand, record both runs" 200 needs=0,5c <<'X'
python ci/register.py --candidate build/candidate --eval build/eval.json --approved-by vast-test --manual-approval
python ci/record_ci.py --offline --failed-run "act log: act-red.log" --passed-run "act log: act-green.log"
X
