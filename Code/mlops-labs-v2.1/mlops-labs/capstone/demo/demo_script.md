# C10.2 live demonstration (10 minutes) and defense (10 minutes)

Freeze 30 minutes before: nothing reaches the cluster except a rollback. The presenter for each part is
the person who did *not* build it.

## Spine (follow one request)
1. Send one support message through the gateway (`curl` with a tenant token and a traceparent).
2. Open its trace: gateway -> model server (version) -> result tier; open the assist draft's headers
   (prompt version, corpus snapshot, model + adapter).
3. Walk the chain in EVIDENCE.md: model version -> MLflow run -> dataset digest -> gate decision -> card.

## Show the system refusing
4. A blocked bad batch (C02.2 quarantine record).
5. A red pull request (C04.1 failed gate run).
6. An unsigned or tag-referenced image denied at admission (C04.2 / Day 10 supply chain).
7. The canary abort and the automatic rollback (C10.1), with the time to restore.
8. A drift alert that started exactly one training run, and no automatic promotion.

## Numbers (every one must open)
Load results CSV, SLO burn panel, cost per 1k requests and per 1M tokens, the optimization gate.

## 12 slides
problem, architecture, data, CI/CD, serving, numbers, optimization, observability, drift, rollout,
governance and cost, what we cut and why.
