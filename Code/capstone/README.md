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
| Intent (sync) | p95 <= 100 ms at 100 req/s | `labs/C05.1-serving-platforms/bench/load.py --acceptance` 5-minute run, results JSON |
| Event path | 95 % scored within 2 s at a 200 events/s burst | `make replay` + consumer lag panel |
| LLM path | TTFT p95 <= 2 s at concurrency 8, 1k-token prompts | `labs/C07.1-llm-serving/bench/bench_llm.py --acceptance` |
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

`make -C capstone ...` uses the repository `.venv` automatically and selects `.venv-feast` for `features` (override with `PY=...`).
Use `DISRUPTION=none` for a baseline. Follow the recovery procedure below for resilience credit.
Model card: `make -C capstone governance` expects `capstone/docs/model_card.md` (from C03.2 Step 5).

Then follow the daily capstone thread at the end of each lab README.

### Draft lineage and soak coverage

For a named adapter, export `ADAPTER_DIGESTS` as the JSON mapping printed by
the C07.1 staging tool. Verify it against the deployed weights before starting
the assist service and refresh it on every adapter change. Unknown adapter
digests return HTTP 422. Base-model requests return a null adapter digest.

Use a dedicated Prometheus source scoped to the tested service. Drive at
least 50 requests/s for 30 complete minutes. The report requires 95% of
the target in every minute and 99% across the window to tolerate sampling
jitter. Missing counts, success buckets or latency samples fail the check.
The overall p95 uses the full window. Record the disruption separately and
verify it against the timeline before awarding credit.

### Acceptance runs

Run from `Code/` with the course environment activated. Verify one dedicated
L4 and the deployed model digest before each test. Set INTENT_URL to the
Triton server root, MODEL_SHA to its ONNX digest and LLM_URL to the vLLM
OpenAI-compatible base URL ending in /v1. Use separate runs on the GPU.

```bash
python labs/C05.1-serving-platforms/bench/load.py --acceptance --target triton \
  --url "$INTENT_URL" --model-digest "$MODEL_SHA" --gpu "1 x L4" \
  --network-path cluster-ip --out capstone/results/intent-acceptance.json
python labs/C07.1-llm-serving/bench/bench_llm.py --acceptance --url "$LLM_URL" \
  --tokenizer assets/qwen3-0.6b --requests 100 --concurrency 8 \
  --out capstone/results/llm-acceptance.json
```

The intent profile schedules 30,000 arrivals over five minutes. Latency includes
queueing from scheduled arrival. A missed window, HTTP failure or invalid prediction invalidates
the run. The p95 limit is 100 ms. Keep the ordinary closed-loop sweep for
comparing platforms. For the LLM test install Transformers, use the same
tokenizer and template as the server and enable usage reporting. The harness
checks the server-reported length of every prompt including chat formatting.
Missing usage, a length other than 1,000 tokens, a failed request or p95 time to
first token above two seconds fails the test. These are shared-prefix prompts.

### Baseline and resilience evidence

`make -C capstone soak DISRUPTION=none` writes `soak_baseline.json`.
A successful baseline reports performance only. For a supervised resilience
run, use a dedicated test deployment with at least two healthy replicas.
From Code/ run `make -C capstone soak DISRUPTION=replica-deleted EVENT=event.json`.
The event file is read from `capstone/` at the end of the run. In a second
terminal observe the approved replica deletion halfway through the 30-minute
run and record replacement readiness before the end. Save a JSON object with
the following fields from the actual cluster timeline.

| Field | Observed value |
|---|---|
| deleted_at | Unix timestamp in seconds of deletion, within 60 seconds of midpoint |
| recovered_at | Unix timestamp in seconds when the replacement was Ready |
| deleted_uid | Original Pod UID |
| replacement_uid | Replacement Pod UID |
| evidence_ref | Location of the retained cluster events and readiness record |

For Prometheus use the same event file with `--event event.json` and
`--disruption replica-deleted`, querying immediately after the load window.
The automated check validates timing, identities, performance and coverage.
A grader must compare the reference with the real events, verify the alert
fired and cleared, and review the other rubric items before final acceptance.
A passing soak never certifies the entire capstone or the 28-day objective.

### Latency and response checks

For raw samples, sort the n observations and select one-based rank
`ceil(p × n)`. The intent, LLM, local canary and soak tools share
`src/mlopslab/percentiles.py`. Decisions use unrounded observations. With
95 samples at 50 ms and five at 3,000 ms, p95 is 50 ms. Prometheus uses
bucket-based histogram estimates, which can differ from raw percentiles.

For the single-text intent request, Triton and KServe must return a finite
FP32 logits tensor of shape [1, 12]. Ray must return a known intent and finite
confidence in [0, 1]. The reference server must return one such prediction,
a model version and a trace ID. Invalid responses count as errors even when
HTTP status is 200. This checks the response contract. Use the golden set
to measure prediction accuracy.
