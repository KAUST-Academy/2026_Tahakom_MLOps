#!/usr/bin/env bash
. "$(dirname "$0")/../lib.sh"
lab_begin C02.2 "Invalid data quarantine" labs/C02.2-data-quarantine
require "the Python environment" "setup.sh step 5" '[ -x .venv/bin/python ] && [ -f data/fixtures/train.parquet ]'

step 2 "Inject and gate" 300 <<'X'
rm -rf ../../data/work/c022 ../../data/work/dvc-remote
python gate/make_landing.py --root ../../data/work/c022
python gate/run_gate.py     --root ../../data/work/c022 || true
jq . ../../data/work/c022/published/_manifest.json | tee m.json; for d in 01 03 06; do expect "2026-04-$d" m.json; done
for d in 02 04 05; do [ -f ../../data/work/c022/quarantine/date=2026-04-$d/record.json ]; done
X
manual 3 "Add your own rule" "open exercise"
step 4a "Dataset v1 in DVC" 200 needs=2 <<'X'
cd ../../data/work/c022
git init -q && git config user.email "vast@course.local" && git config user.name "vast"
dvc init -q && dvc remote add -d local ../dvc-remote
dvc add published && git add published.dvc .gitignore .dvc/config
git commit -qm "dataset v1: 01 03 06" && git tag v1 && dvc push
X
step 4b "Repair and rerun" 300 needs=4a <<'X'
python gate/repair.py --root ../../data/work/c022 --partition 2026-04-02 --fix rename:message=text
python gate/repair.py --root ../../data/work/c022 --partition 2026-04-04 --fix drop-invalid
python gate/repair.py --root ../../data/work/c022 --partition 2026-04-05 --fix reject
python gate/run_gate.py --root ../../data/work/c022 || true
jq . ../../data/work/c022/published/_manifest.json | tee m.json; for d in 02 04; do expect "2026-04-$d" m.json; done
[ -f ../../data/work/c022/quarantine/date=2026-04-04/rejected.parquet ]
X
step 5 "Version and restore" 300 needs=4b <<'X'
cd ../../data/work/c022
dvc add published && git commit -qam "dataset v2: + 02 04" && git tag v2 && dvc push
git checkout v1 -- published.dvc && dvc checkout published; ls published
cd ../../../labs/C02.2-data-quarantine
python gate/dataset_version.py --root ../../data/work/c022 --record
(cd ../../data/work/c022 && git checkout v2 -- published.dvc && dvc checkout published)
X
step 6 "Reviewed decision" 120 needs=5 <<'X'
python gate/review.py --root ../../data/work/c022 --reviewer vast-test --decision approve \
  --rationale "02 rename confirmed with upstream; 04 dropped 33 invalid rows (kept); 05 awaiting resend"
X
