# Production readiness review: <service> <release tuple>

Decision: APPROVE | CONDITIONAL (expiry, owner, compensating control) | BLOCK
Reviewers (separation of duties: author is not approver):

## ML Test Score (score 0-2 per item; capstone requires >= 2 per area)
| Area | Item | Evidence record | Score |
|---|---|---|---|
| Data | schema and range checks block bad data | C02.2/quarantine | |
| Data | dataset versions are recorded with every model | C03.1/candidates | |
| Model | slices and calibration evaluated before release | C03.2/evaluation_report | |
| Model | non-inferiority to champion with CIs | C03.2/gate_decision, C04.1/ci_runs | |
| Infrastructure | rollback rehearsed and timed | C10.1/canary, C04.2/gitops | |
| Infrastructure | admission enforces digests and model cards | C04.2/admission | |
| Monitoring | burn-rate alerts fire and clear | C09.2/incident | |
| Monitoring | drift and realized quality both tracked | C09.1/drift_report | |

## Security and privacy
- [ ] no static credentials in git or images (ESO-owned secrets)
- [ ] gateway authn/z matrix passed (C05.2/security_matrix)
- [ ] agent tool allowlist and caps tested against injection (C07.2/permissions)
- [ ] payload logs redacted; retention 7 days for logs, 30 days for transcripts
- [ ] PDPL: lawful basis, purpose, cross-border transfer assessment recorded (governance/pdpl_mapping.md)

## Residual risks accepted (link to risk register rows)
