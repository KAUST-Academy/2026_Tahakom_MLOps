# Lab C02.2 - Invalid Data Quarantine

**Day 2 - Production ML Pipelines - 120 min + 30 min capstone thread**

Six daily partitions land; three are broken in the ways real upstreams break:
a renamed column, out-of-domain values, and a stale re-send. You make a
versioned Great Expectations suite block them before anything downstream can
read them, keep the evidence of why, repair what is repairable, and show which
partitions became visible and on whose decision. Every published state is a
DVC dataset version you can restore exactly, which is what lets a training run
name the data it was trained on.

Route: identical on CPU and GPU (pure data work). Time on a laptop: under a minute per run.
Your own Windows PC: set it up with [C01.1's OWN_GPU.md](../C01.1-gpu-container-isolation/OWN_GPU.md) (prerequisites and Python environment).

## Requirements and run times

No GPU, no cluster: only `make venv` and git. Tested on 31 December 2026: 46 vCPU, 98 GB RAM, Ubuntu 22.04.
Command time only, without reading:

| Step | Time |
|---|---|
| 2 inject and gate | 10 s |
| 4 snapshot, repair, rerun | 25 s |
| 5 version and restore | 5 s |
| 6 decision | 5 s |

Step 3 is your own rule: not timed.

## Step 1 - Read the contract (10 min)

Open `gate/run_gate.py` and `gate/suite.py`. Answer before running anything:

1. What is the only thing a consumer is allowed to read? (`published/_manifest.json`)
2. Why is the partition copied to a staging directory and then renamed?
3. Which rule catches a file that is perfectly formed but three weeks old?
4. Why does the quarantine record copy category values but never message text?

## Step 2 - Inject and gate (20 min)

```bash
cd labs/C02.2-data-quarantine
python gate/make_landing.py --root ../../data/work/c022
python gate/run_gate.py     --root ../../data/work/c022
cat ../../data/work/c022/published/_manifest.json
cat ../../data/work/c022/quarantine/date=2026-04-0*/record.json
```

Expected: 01, 03, 06 published; 02 (schema), 04 (range), 05 (stale) quarantined.
For 02, notice the cascade: one renamed column fails three rules. Which one is
the root cause, and which would you alert on?

## Step 3 - Make a rule earn its place (15 min)

Add one rule you think is missing to `build_suite`, bump `SUITE_VERSION` to `v2`,
and rerun on a fresh landing. Candidates: Arabic share between 5 % and 60 %
(`ExpectColumnValuesToBeInSet` with `mostly`, or a custom check), no duplicate
`message_id` across partitions, `text` not only digits. Show one partition it
would have caught, or explain why it is noise. On the shipped fixtures none of the
three candidates fires (Arabic share is 21-25 %, no duplicate ids, no digit-only text),
so expect to argue "noise" unless you inject a fault into a clean partition yourself.
Do this step before Step 4: `make_landing.py` refuses to wipe a root that already holds
the Step 4 git/DVC repo. `repair.py --fix drop-invalid` applies the v1 rules only.

## Step 4 - Snapshot, repair and rerun safely (25 min)

Before changing anything, make what consumers can read now dataset version v1.
A local directory stands in for the DVC remote (S3 or MinIO in the cluster):

```bash
cd ../../data/work/c022
git init -q && git config user.email "$(whoami)@course.local" && git config user.name "$(whoami)"
dvc init -q && dvc remote add -d local ../dvc-remote
dvc add published && git add published.dvc .gitignore .dvc/config
git commit -qm "dataset v1: 01 03 06" && git tag v1 && dvc push
cd ../../../labs/C02.2-data-quarantine
```

Then repair:

```bash
python gate/repair.py --root ../../data/work/c022 --partition 2026-04-02 --fix rename:message=text
python gate/repair.py --root ../../data/work/c022 --partition 2026-04-04 --fix drop-invalid
python gate/repair.py --root ../../data/work/c022 --partition 2026-04-05 --fix reject
python gate/run_gate.py --root ../../data/work/c022          # 01/03/06 are no-ops; 02 and 04 publish
```

Check: rerunning did not touch already-published partitions (`no-op`), the 33
dropped rows of 04 are kept in `quarantine/date=2026-04-04/rejected.parquet`,
and 05 is still invisible. Why is "fix the timestamps downstream" the wrong
repair for 05?

## Step 5 - Version and restore the dataset (20 min)

```bash
cd ../../data/work/c022
dvc add published && git commit -qam "dataset v2: + 02 04" && git tag v2 && dvc push
git checkout v1 -- published.dvc && dvc checkout published    # back to what C03.1 trained on
ls published                                                   # 01 03 06 only
cd ../../../labs/C02.2-data-quarantine
python gate/dataset_version.py --root ../../data/work/c022 --record
(cd ../../data/work/c022 && git checkout v2 -- published.dvc && dvc checkout published)
```

`dataset_version.py` reads, never changes: both versions' directory hashes,
whether the files on disk match the version checked out (`dvc status`), and
whether the remote holds every version (`dvc status -c`). Questions:

1. Git stores 1 KB per version; where are the parquet files, and what happens
   to a colleague who clones without access to the remote?
2. A model was trained on v1 last week. Which two values do you log with the
   run so that "which data trained this model?" is a lookup (C03.1 tags MLflow
   runs with them)?
3. Partition 04 lost 33 rows between quarantine and v2. Where would an auditor
   find them, and why are they not in the dataset version?

## Step 6 - Reviewed publish decision (15 min)

```bash
python gate/review.py --root ../../data/work/c022 --reviewer "$(whoami)" --decision approve \
  --rationale "02 rename confirmed with upstream; 04 dropped 33 invalid rows (kept); 05 awaiting resend"
make -C ../.. evidence-check LAB=C02.2
```

The review exports the suite to `rules/suite_vN.json` for the current suite version
(`suite_v1.json` ships with the lab; after the Step 3 bump you get `suite_v2.json`;
commit it) and records
which partitions are visible, which are not and why. Cite the dataset version
tag (v2) in your rationale when you publish for real.

## Evidence

`validation_rules`, `quarantine`, `dataset_version`, `publish_decision` in `evidence/C02.2/`.

## Capstone thread (30 min, M2)

Put the suite in your team repository and make it the first blocking step of
your C02.1 pipeline: `validate` must read the published manifest only. M2 asks
for one bad batch that fails the run and is quarantined; you now have it.
