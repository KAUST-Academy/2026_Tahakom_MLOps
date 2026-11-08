# Saudi regulatory mapping for the capstone service (complete with the DPO and security owner)

An engineering checklist, not a legal determination. The DPO and the security
owner confirm which items apply; the Day 10 slide "Saudi Regulatory Context"
and lab X3 explain each one. Regulations checked November 2026: re-check the
status of the draft amendments before relying on this page.

## Personal Data Protection Law (PDPL) and its Implementing Regulation (SDAIA)

In force since 14 September 2023; enforceable since 14 September 2024. Draft
amendments to the Implementing Regulation were in public consultation from
6 October to 5 November 2026 (marked "draft" below).

| Obligation (summary) | Engineering control in this system | Evidence | Owner | Status |
|---|---|---|---|---|
| Lawful basis and purpose per processing activity | RoPA entry per activity (`ropa.yaml`); legitimate-interest assessment for training | ropa.yaml, docs/decisions | DPO | TODO |
| Data minimisation | redaction before logs and LLM calls; predictions topic holds no text | C09.1/correlated_trace, X3/pdpl_check | platform | TODO |
| Retention and destruction | Kafka retention and lifecycle rules equal the RoPA, checked in CI | X3/pdpl_check | platform | TODO |
| Data subject rights within 30 days (access, correction, destruction) | DSR drill across snapshots, features, label queue; model lineage decision | X3/dsr_access, X3/dsr_erasure | ops + DPO | TODO |
| Transfers outside the Kingdom (adequacy, safeguards, risk assessment) | every store has a location; out-of-Kingdom stores need a declared mechanism | X3/pdpl_check | DPO | TODO |
| Breach notification to SDAIA within 72 hours (current: where harm is likely; draft: always) | PDPL breach clock on the incident timeline | X3/breach_clock, C09.2/incident | SRE + DPO | TODO |
| DPIA for high-risk processing (draft: adds automated decisions, emerging technologies) | DPIA for intent routing (automated) recorded before launch | docs/dpia.md | DPO | TODO |
| Registration in the national register of controllers (draft: mandatory when transferring abroad) | registration status recorded in the RoPA | ropa.yaml | DPO | TODO |
| Storage in the Kingdom (draft Art. 23 localisation) | production stores on in-Kingdom locations; sandbox uses synthetic data only | X3/pdpl_check readiness list | platform | TODO |
| Privacy notice in clear language customers use (draft: Arabic for most) | notice text owned by legal; served in Arabic and English | product | legal | TODO |

## NCA cybersecurity controls (where the entity is in scope)

ECC-2:2024 applies to government entities and to operators of critical
national infrastructure; CCC-2:2024 adds cloud requirements for providers and
tenants. Data localisation moved from ECC to the NDMO/SDAIA rules.

| Control area | Engineering control | Evidence | Owner | Status |
|---|---|---|---|---|
| Identity and access | namespace-scoped roles, workload identity, no static keys | C04.2/admission, platform/addons/external-secrets.yaml | security | TODO |
| Vulnerability management | image scan gate, nightly rescan, SBOM, signed images | C04.2/supply_chain | security | TODO |
| Logging and monitoring | audit logs without secrets or raw PII; alert routing | C05.2/security_matrix, C09.2/incident | SRE | TODO |
| Cloud tenant controls (CCC) | provider and region registered for the data classification in use | architecture doc | security | TODO |

## NDMO data classification and SDAIA AI guidance

| Item | Engineering control | Evidence | Owner | Status |
|---|---|---|---|---|
| Classify each dataset (four levels by impact: high, medium, low, none) | classification field per store in the RoPA; hosting chosen to match | ropa.yaml | data owner | TODO |
| AI Ethics Principles (SDAIA, 2023): fairness, privacy, transparency, accountability, reliability | slice floors (Arabic), model card, human review of drafts, PRR | C03.2, governance pack | model owner | TODO |
| Generative AI guidelines (SDAIA, 2024): output verification, disclosure, deepfake safeguards | grounded drafts with sources, human sends every reply, guardrails | capstone rag_eval, X2/arabic_llm_eval | product | TODO |
