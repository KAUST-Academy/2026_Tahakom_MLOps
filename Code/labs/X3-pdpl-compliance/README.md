# Lab X3 - PDPL Compliance as Engineering Controls (extension, 90 min)

**Extension to Day 10 - AI Deployment and Governance.** Run it in the Day 9 or
Day 10 buffer, or as part of the capstone governance work (M6).
The required minimum is already in C10.1 Step 6 (the governance gate: RoPA
versus deployment, a data subject access drill, the model card); this lab goes
deeper: log scanning, erasure with a receipt, and the breach clock.

The Saudi Personal Data Protection Law (PDPL) and its Implementing Regulation
(SDAIA) have been enforceable since 14 September 2024. A policy document does
not show compliance; a system that can answer "where is this person's data,
for how long, and who saw it?" on demand does. You turn four obligations into
checks that run in CI and drills that produce evidence. This is engineering
support for the DPO, not legal advice.

Route: identical everywhere (data and configuration work). All data is synthetic.

Regulatory status to state at the start (re-check before each delivery):
PDPL in force since 14 September 2023, enforceable since 14 September 2024;
draft amendments to the Implementing Regulation were in public consultation
from 6 October to 5 November 2026 (in-Kingdom storage, mandatory breach
notification, wider DPIA triggers, registration for transfers abroad).

**Prerequisites** (from earlier labs; run the fallbacks from the `Code/` folder):

- Step 2: the C05.2 gateway with its keys (C05.2 Step 1, fallback `(cd labs/C05.2-secure-serving && python tools/issue_token.py keys)`),
  the C03.1 model (fallback in the C09.1 README) and the C09.1 trace demo, which writes the two log files.
- Step 3: the C03.1 model for the label queue (same fallback), and the customer feature table:
  `python capstone/features/make_customer_features.py` (plain pandas, no Feast needed).
- Step 4: nothing, the tabletop below creates its own timeline.

## Step 1 - The record of processing activities (20 min)

Read `capstone/governance/ropa.yaml`. For each activity: purpose, lawful basis,
NDMO classification, stores with retention and location, transfers.

```bash
cd labs/X3-pdpl-compliance
python pdpl_check.py
```

All checks pass, and the readiness list names A1 (intent routing is an
automated decision: a DPIA trigger under the draft). Now break it on purpose:
change `retention.ms` of `support.requests` in
`capstone/deploy/platform/kafka-topics.yaml` to 30 days and rerun. Then move
the A3 training snapshots to `aws-eu-central-1` without a transfer entry.
Which check fails each time, and who must approve the fix?

## Step 2 - No raw personal data in logs (15 min)

Run the C05.2 gateway and the C09.1 trace demo (or reuse their logs), then:

```bash
python pdpl_check.py --logs ../C05.2-secure-serving/gateway.log ../../model.log
```

Expected: clean, because the gateway logs `pii_kinds` and never values. Add a
debug `print(body)` to the gateway, send the PII request again, rerun: the
check fails on `national_id` and `phone`. Remove the print, then restart the gateway
into a fresh log (`pkill -f "gateway.app:app"` and start it again with `> gateway.log`, as in C09.1) and rescan:
the leaked line stays in the old log until you purge it, and that purge is part of the remediation. Epoch
timestamps in the JSON log lines (`"ts": 1795682779.664`) are not national ids; the scanner skips them.

## Step 3 - A data subject request across the ML stores (35 min)

```bash
make -C ../../capstone label-queue        # builds the label queue store (C10.2 prerequisite)
python dsr_drill.py init                   # copies stores to data/work/x3; fixtures are never edited
python dsr_drill.py access --customer C0042
python dsr_drill.py erase  --customer C0042 --by "<your name>"
python dsr_drill.py access --customer C0042 --record-as dsr_access_after   # all stores: 0 rows
```

`init` lists any store it could not copy ("skipped ..."). The erasure receipt names the stores it
did not cover (`stores_missing`, `complete: false`): build the missing one and repeat from `init`
rather than submitting a receipt for 3 of 4 stores. The second `access` is recorded under its own
name so the evidence keeps what was found before the erasure.

Read the receipt in `evidence/X3/dsr_erasure.json`: rows removed per store,
digests before and after, and the model versions trained on a snapshot that
contained the customer. Deleting rows does not remove what a model learned.
Write your team's decision in `--model-decision` and defend it: retrain at
the next scheduled cycle, retrain now, or (for an LLM adapter trained on
the data) retire the adapter. What would make "retrain now" mandatory?

## Step 4 - The breach clock (20 min)

Play C09.2 scenario S6 (personal data in a debug log) as a tabletop, using the
incident timeline. A self-contained version (the roles, not your login, go in `--by`):

```bash
export INCIDENT_LOG=$PWD/incident-x3.jsonl
T=../C09.2-incident-response/incident/timeline.py
python $T inject --scenario S6 --by instructor
python $T declare --sev 2 --by incident-commander
python $T note --text "debug print wrote request bodies to gateway.log" --by scribe
python $T mitigate --action "removed the print, purged and rotated the logs" --by engineer
python $T resolve --by incident-commander
python breach_clock.py --incident-log $INCIDENT_LOG --personal-data --likely-harm \
  --subjects 1200 --categories "message text" "phone number"
```

The SDAIA deadline is 72 hours from awareness. Questions: when does
"awareness" start, at the alert, the declaration or the confirmation? Which
facts in the notification draft can only come from the platform (scope,
categories, count, measures), and are they in your evidence today?

## Evidence

`pdpl_check`, `dsr_access`, `dsr_erasure`, `breach_clock` in `evidence/X3/`.

```bash
make -C ../.. evidence-check LAB=X3
```

## Capstone thread

Complete `capstone/governance/pdpl_mapping.md` with your evidence links and
add `pdpl_check.py` to the capstone CI next to the Kyverno tests.
