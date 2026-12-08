# Enterprise MLOps Capstone (C10.2)

A bank-and-telco provider, ICOP (fictional), receives millions of support
messages a month in Arabic and English across the app, web chat and call
transcripts. Teams build and operate three things:

1. **Intent routing**: real-time classification of the incoming stream (Kafka) and a synchronous API.
2. **Grounded agent assist**: an LLM drafts replies from the ICOP policy corpus; a human agent sends them.
3. **Platform controls**: audit trail, drift alerts, safe rollouts, documented and governed models.

The first two are ML engineering; the third is what makes it MLOps, and it is the one a model-risk
function can veto a launch over.

## What is provided

| Asset | Where | Notes |
|---|---|---|
| Intent data | `data/fixtures/` (`make fixtures`) | deterministic, English + Arabic, replay windows for drift; banking77 optional via `scripts/fetch_assets.py` |
| Policy corpus | `capstone/rag/corpus/` (52 docs, about 33k tokens, `make -C capstone corpus`) | snapshot digest in `CORPUS.json` |
| Customer features | `capstone/features/` (Feast project, 300 customers, daily snapshots; `make -C capstone features`) | parity test offline vs online; separate venv: `requirements/feast.txt` |
| RAG evaluation set | `capstone/eval/rag_qa.jsonl` (76 Q/A: 37 English, 39 Arabic in MSA and Gulf colloquial) | each item names its source document and expected fact |
| Judge set | `labs/C03.2-candidate-evaluation/fixtures/` (50 pairs, 20 human labels) | |
| Agent tasks | `labs/C07.2-agent-operations/tasks/tasks.jsonl` (20 tasks) | |
| Code | every lab folder, `src/mlopslab/`, `capstone/services/` | the capstone wires lab components together |
| Models | tiny intent model (CPU route) or DistilBERT multilingual (GPU route); Qwen3-0.6B + LoRA adapters | `scripts/fetch_assets.py` for the GPU route |

## Acceptance targets (one NVIDIA L4 per team; CPU-only teams agree fallback targets at M1)

| Area | Target | Verified by |
|---|---|---|
| Intent (sync) | p95 <= 100 ms at 100 req/s | `labs/C05.1/bench/load.py` 5-minute run, results CSV |
| Event path | 95 % scored within 2 s at a 200 events/s burst | `make replay` + consumer lag panel |
| LLM path | TTFT p95 <= 2 s at concurrency 8, 1k-token prompts | `labs/C07.1/bench/bench_llm.py` |
| Reliability | SLO written: 99.5 % of requests succeed in < 300 ms over 28 days. Soak: >= 30 min at 50 req/s with a replica deleted half way, error ratio <= 0.5 %, p95 and every minute's p95 <= 300 ms. Burn-rate alert fires on an injected fault and clears after mitigation. No single replica (2+ replicas, PDB). | `make soak` (`tools/soak_report.py`), C09.2 incident record, chart PDB |
| Quality gate | candidate non-inferior to champion with CIs | C03.2 / C04.1 gate records |
| RAG, overall | hit@3 >= 0.90; guardrails 100 % | `make rag-eval` (`eval/rag_eval.py`) |
| RAG, Arabic gate | Arabic hit@3 >= 0.85 and English hit@3 >= 0.90, each on its own slice; Arabic fact correctness >= 0.80 and Arabic replies in Arabic >= 0.95 with a real model; no item that passed in the previous release fails | `make rag-eval`; reference CPU build: Arabic hit@3 0.87 with light stemming (0.74 without, which fails). The 39 Arabic items are 3 phrasings of 13 policies, so the 95 % interval is computed over policies (0.72 to 1.00: passes, not proven) and the per-policy results are reported |
| Cost, security | cost per 1k requests and per 1M tokens; no static credentials | cost sheet, Kyverno report |

## Milestones (each is evidence, not a description)

| M | When | Evidence |
|---|---|---|
| M1 | Day 1 | `verify-platform` passes; quota, queues, priority in git (C01.1, C01.2) |
| M2 | Days 2-3 | pipeline run manifest, a quarantined bad batch, feature parity, candidates with lineage (C02.x, C03.x) |
| M3 | Day 4 | a green and a deliberately red CI run, GitOps deploy, admission denials (C04.x) |
| M4 | Days 5-8 | secure serving, optimization gate, LLM + RAG + LoRA, scaling traces (C05-C08) |
| M5 | Day 9 | correlated trace, drift report, a fired and cleared burn-rate alert (C09.x), the RAG gate per language, a 30-minute soak |
| M6 | Day 10 | governance pack complete, governance gate PROMOTE, canary abort and rollback (C10.1, `make governance`) |
| M7 | Day 10 | live demo and defense (`demo/demo_script.md`), `make evidence` |

Twelve hours of the lab time are capstone time: a 30-minute thread at the end of each day (5 hours)
and 7 hours of integration, verification and demonstration.

## Team roles

A platform and delivery (owns `make up`), B data and training (owns the CT trigger), C serving and
performance, D reliability and governance (owns the demo script). Three-person teams move D's
observability duties to C and its governance duties to A. The integration owner rotates each milestone.

## Scoring

`rubric.yaml`: infrastructure 10, data 15, tracking 10, CI/CD/CT 15, serving 20, observability 15,
governance 10, presentation 5. Points = band x weight / 5; pass 70, distinction 85. Numbers without a
run behind them are scored as absent. Caps at band 2: a bypassed gate, credentials in git, a served
version with no card. `make evidence` builds `EVIDENCE.md`, the page graders open first.

## Getting started

```bash
make venv fixtures                    # repository root
make -C capstone corpus
make -C capstone up verify-platform   # cluster route
make -C capstone pipeline train evaluate   # train runs a 4-trial HPO search into the "capstone" study first (TRIALS=n)
make -C capstone label-queue          # M5: active learning queue (uncertain + random sample)
python -m venv .venv-feast && .venv-feast/bin/pip install -r requirements/feast.txt -e . \
  && PY=$PWD/.venv-feast/bin/python make -C capstone features     # M2 feature parity
```

`make -C capstone ...` uses the repository `.venv` automatically (override with `PY=...`).
`make -C capstone soak` needs `DISRUPTION="what you did half way"` (or `DISRUPTION=none`): the record states it
as you give it, and a soak without a disruption is reported as such.
Model card: `make -C capstone governance` expects `capstone/docs/model_card.md` (from C03.2 Step 5).

Then follow the daily capstone thread at the end of each lab README.
