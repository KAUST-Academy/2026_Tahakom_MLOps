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
check fails on `national_id` and `phone`. Remove the print.

## Step 3 - A data subject request across the ML stores (35 min)

```bash
make -C ../../capstone label-queue        # builds the label queue store (C10.2 prerequisite)
python dsr_drill.py init                   # copies stores to data/work/x3; fixtures are never edited
python dsr_drill.py access --customer C0042
python dsr_drill.py erase  --customer C0042 --by "<your name>"
python dsr_drill.py access --customer C0042   # all stores: 0 rows
```

Read the receipt in `evidence/X3/dsr_erasure.json`: rows removed per store,
digests before and after, and the model versions trained on a snapshot that
contained the customer. Deleting rows does not remove what a model learned.
Write your team's decision in `--model-decision` and defend it: retrain at
the next scheduled cycle, retrain now, or (for an LLM adapter trained on
the data) retire the adapter. What would make "retrain now" mandatory?

## Step 4 - The breach clock (20 min)

Play C09.2 scenario S6 (personal data in a debug log) as a tabletop, using the
incident timeline, then:

```bash
export INCIDENT_LOG=../C09.2-incident-response/incident.jsonl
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
