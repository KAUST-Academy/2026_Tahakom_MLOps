# OWASP Top 10 for LLM Applications: controls in the capstone

| Risk | Where it applies | Control | Evidence |
|---|---|---|---|
| LLM01 Prompt injection | CRM notes, retrieved policy text | data-not-instructions prompt rule; tool allowlist; argument caps | C07.2/permissions |
| LLM02 Sensitive information disclosure | drafts, logs, traces | redaction before LLM and logs; PII-echo guardrail | C09.1/correlated_trace |
| LLM05 Improper output handling | drafts sent to customers | human agent reviews every draft; guardrail fallback | capstone/rag_eval |
| LLM06 Excessive agency | agent tools | refunds capped, deletes impossible, approvals above threshold | C07.2/resume, C07.2/permissions |
| LLM10 Unbounded consumption | gateway, vLLM | per-tenant rate limits, token budgets (LiteLLM keys), max_tokens | C05.2/overload |
