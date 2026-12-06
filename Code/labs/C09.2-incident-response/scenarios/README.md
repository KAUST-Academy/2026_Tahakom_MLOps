# Incident scenario cards (instructor injects; teams respond)

Teams of three: incident commander (IC), scribe, subject-matter expert (SME).
Each team draws one card. Mitigate within 15 minutes using only the
pre-approved switches below; diagnosis waits until the service is safe.

## First five minutes

1. IC declares the incident and a severity (SEV1: users failing now; SEV2: degraded; SEV3: no user impact yet).
2. Scribe starts the timeline: `python incident/timeline.py declare --sev 2 --by "$IC"`.
3. Look at the board: is it up, is it fast, is it right, is it cheap? Which one moved first?
4. Pick a pre-approved mitigation, apply it, record it: `timeline.py mitigate --action "$ACTION"`.
5. Verify recovery against the SLO, not against a feeling: `timeline.py resolve` when the burn-rate alert clears.

## Pre-approved switches

| Switch | Command | Undo |
|---|---|---|
| Roll back the model | `git revert` the last `values-staging.yaml` change; Argo CD syncs (C04.2). Without Argo CD: `helm -n team-a-staging rollback team-a-intent-staging <revision>` | revert the revert |
| Registry rollback | `python labs/C04.1-gated-registry-release/ci/promote.py --rollback` | promote again |
| Scale out | raise `minReplicaCount` in the ScaledObject by PR | lower it |
| Shed tier 2 | lower `admission.max_inflight` in the gateway policy by PR | restore |
| Stop the canary | `kubectl argo rollouts abort intent -n team-a-staging` (C10.1) | `retry` |

## S1 - Retrain regression (quality)

Injection: `incident/inject.sh S1` (`scenarios/s1.yaml`: `server.inject.wrongRate=0.25`, a "new model" that is fast, error-free and wrong 25 % of the time).
Signals that should move: `PredictionMixShift`, the low-confidence share, agent edit rate. Latency and errors stay green.
Expected: no page. If you notice, it is from the quality panels. Mitigation: rollback.

## S2 - Dependency latency

Injection: `incident/inject.sh S2` (`scenarios/s2.yaml`: 400 ms on 60 % of requests).
Signals: `IntentLatencyP95High` after 5 minutes, queue depth, autoscaler adding replicas that do not help.
Mitigation: rollback or shed tier 2. Why does scaling out not fix a slow dependency?

## S3 - Error spike

Injection: `incident/inject.sh S3` (`scenarios/s3.yaml`: `server.inject.errorRate=0.5`) for 15 minutes. By hand, note that Helm's `--set` turns `0.5` into a string and the chart schema wants a number: use `--set-json server.inject.errorRate=0.5` or `-f scenarios/s3.yaml`.
Prediction first: `python incident/predict_alert.py --error-rate 0.5 --duration-min 15` (page at about minute 8).
Mitigation: rollback. Compare the predicted and the actual alert time.

## S4 - Cost spike (the quiet one)

Injection: the instructor starts four idle GPU notebooks in your namespace (C01.2 `load-tiny`-style pods with `sleep`).
Signals: nothing pages. `GPUIdleAllocated` needs 2 hours. The showback table (C01.2) shows it.
Expected outcome in most cohorts: detected late or not at all. Write the alert you wish you had.

## S5 - Input drift

Injection: replay `replay_shifted` through the gateway and push drift metrics (`C09.1 --push-metrics`).
Signals: `ModelInputDrift` ticket routed to the CT webhook; realized quality barely moves.
Correct response: investigate, start one CT run, do not promote without the gate.

## S6 - Personal data in a debug log (tabletop, PDPL)

Injection (tabletop): a hotfix enabled request-body logging in the gateway two
days ago; the log shipper copied those lines to a bucket shared with a vendor.
About 1,200 customers' messages, some with phone numbers, are in it.
Signals: nothing pages; it is found by the log PII scan (`labs/X3-pdpl-compliance/pdpl_check.py --logs`)
or by the vendor. Mitigation: stop the logging, revoke the vendor's access,
purge the copies, and start the PDPL breach clock
(`labs/X3-pdpl-compliance/breach_clock.py`): SDAIA is notified within 72 hours
of awareness. Who decides on notification? (The DPO, with facts from the platform team.)
