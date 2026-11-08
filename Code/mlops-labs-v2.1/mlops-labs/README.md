# Production MLOps - Labs, Code and Capstone (version 2.1)

Everything a learner runs during the 10-day course: 20 required labs (C10.2 is
the capstone demonstration), 3 extension labs, the shared
`mlopslab` package, the platform bootstrap for the cloud sandbox, and the
capstone. The lab guide (PDF) explains each lab; this repository is what the
guide's commands run against.

All data is synthetic and deterministic (ICOP, a fictional bank-and-telco
support centre, English and Arabic), so every team sees the same numbers and
the reference answers in the instructor notes hold.

## What changed in version 2.1

- Evidence: `evidence/requirements.yaml` now also covers the capstone records
  (`capstone/rag_eval`, `soak`, `governance_pack`, `demo`) and C10.2; a test
  checks that every rubric record has a requirement and that every new v2 record
  is produced with all its required keys. The lab guide's Day 1 to 10 evidence
  handoff tables are generated from this file.
- Evaluation rigor: Arabic results are reported with uncertainty grouped by
  policy (`mlopslab.metrics.grouped_rate`: cluster bootstrap over the 13
  policies, design effect, effective sample size, per-policy results) in the
  capstone RAG evaluation and in X2, instead of treating 39 correlated
  phrasings as independent. Reference: Arabic hit@3 0.87, 95 % interval by
  policy 0.72 to 1.00, about 22 effective items: "passes, not proven".

## What changed in version 2.0

- Hands-on where v1 was theory: Kafka stream landing with a consumer crash and
  an idempotent sink, required Feast parity (C02.1); DVC dataset versions with a
  verified restore (C02.2); an active-learning round measured against random
  labelling (C03.2); an edge node with store-and-forward and digest-verified
  model updates (C08.1); a required privacy and governance gate before every
  canary (C10.1).
- Capstone acceptance: the RAG gate is per language (Arabic hit@3 >= 0.85 on
  39 Arabic items, MSA and Gulf colloquial; English >= 0.90; per-item
  regression), BM25 gains Arabic light stemming, fact checks use each fact's
  decisive phrase; reliability is a written SLO plus a 30-minute soak at target
  load with a disruption, and a fired-and-cleared burn-rate alert, instead of
  "99.5 % over the demo window".
- Consistency: 14 bytes/param saved in a checkpoint versus 16 bytes/param in
  training memory is explained in code and on both slides; the C05.1 comparison
  runs under one benchmark protocol that `compare.py` enforces.
- Copyability: every shell block in the lab guide and in these READMEs passes
  `bash -n` as printed and uses `"$VARIABLES"` instead of `<placeholders>`
  (`make lint`).

## Two routes through every lab

| Route | Needs | What it proves |
|---|---|---|
| **CPU** | a laptop or a CPU VM, Python 3.11+, Docker; `kind` for the cluster steps | every concept, gate and evidence record, with a tiny intent model and teaching doubles (mock LLM, fake GPU capacity, recorded DCGM trace) |
| **GPU** | the cloud sandbox: an EKS cluster with one NVIDIA L4 node per team (`g6.xlarge`), A100 optional | the same steps on real GPUs: MIG/time-slicing, DCGM, TensorRT, Triton, vLLM, DeepStream |

Each lab README has a "Routes" table saying exactly which steps differ.
Evidence records carry a label (`measured`, `demonstrated`, `analyzed`,
`analyzed-recorded-trace`) so a CPU-route number is never mistaken for a GPU
measurement.

**Hardware assumption.** The GPU route is written for an L4 (24 GB, Ada, FP8
capable, no MIG) and notes the A100 differences (MIG profiles, no FP8 math)
where they matter. The L4 has no MIG, so C01.1 shares the GPU with
time-slicing and compares it with MIG on paper; a site with A100 or H100 nodes
can add a MIG step via `migStrategy` and the MIG manager in
`platform/helm-values/gpu-operator.yaml`.

## Quick start

```bash
make venv              # .venv with the CPU route (requirements/dev.txt)
make fixtures          # deterministic data under data/fixtures (about 20 s)
make check-env         # what this machine supports
make test-fast         # course self-test, about 3 minutes on a laptop
```

Then open the lab guide at Day 1 and `labs/C01.1-gpu-container-isolation/README.md`.

Command blocks are copy-pasteable as printed. Values you supply (a run id, a
registry, a measured time) are shell variables such as `"$TRACE_ID"`: set them
first. `make lint` checks every shell block in the Markdown files with `bash -n`.

Cluster route (sandbox or kind):

```bash
# cloud sandbox (instructor creates it once per team, see platform/terraform/sandbox)
aws eks update-kubeconfig --name mlops-team-a
platform/bootstrap.sh && platform/verify-platform.sh

# CPU route
kind create cluster --config platform/kind/cluster.yaml
platform/kind/fake-gpus.sh
platform/bootstrap.sh --cpu && platform/verify-platform.sh
```

## Schedule (5 hours of lab time per day)

Two labs of about 2 hours each, then a 30-minute capstone thread; the rest is
buffer for setup problems and discussion. Day 10 is one lab plus the capstone
demo.

| Day | Lab | Folder |
|---|---|---|
| 1 | GPU container isolation | `labs/C01.1-gpu-container-isolation` |
| 1 | GPU platform evidence (utilization, Xid remediation, I/O stall budget, showback) | `labs/C01.2-gpu-platform-evidence` |
| 2 | Reproducible pipeline (local, KFP v2 or Airflow 3), Kafka stream landing through a crash, Feast parity | `labs/C02.1-reproducible-pipeline` |
| 2 | Invalid data quarantine (Great Expectations gate) and DVC dataset versions | `labs/C02.2-data-quarantine` |
| 3 | Training, HPO and recovery (DDP/FSDP2, async checkpoints, Optuna) | `labs/C03.1-training-hpo-recovery` |
| 3 | Candidate quality gates (CIs, slices, calibration, LLM judge agreement, active learning vs random) | `labs/C03.2-candidate-evaluation` |
| 4 | Gated registry release (GitHub Actions, MLflow aliases, approvals) | `labs/C04.1-gated-registry-release` |
| 4 | GPU infrastructure delivery (Terraform, Kyverno, Helm, Argo CD) | `labs/C04.2-gpu-infrastructure-delivery` |
| 5 | Serving platform comparison under one benchmark protocol (Triton, KServe, Ray Serve; batch and async contracts) | `labs/C05.1-serving-platforms` |
| 5 | Secure serving (JWT gateway, tenant admission, overload, batching) | `labs/C05.2-secure-serving` |
| 6 | Optimization gates (ORT INT8, TensorRT, calibration traps) | `labs/C06.1-optimization-gates` |
| 6 | Multi-camera inference capacity (DeepStream) | `labs/C06.2-multicamera-capacity` |
| 7 | Distributed LLM serving (placement, vLLM, prefix cache, LoRA) | `labs/C07.1-llm-serving` |
| 7 | Observable agent recovery (LangGraph, tool gateway, approvals) | `labs/C07.2-agent-operations` |
| 8 | Tiered architecture, caching and an edge node (store-and-forward, verified updates) | `labs/C08.1-tiers-and-caching` |
| 8 | Autoscaling and failure recovery (KEDA fallback) | `labs/C08.2-autoscaling-recovery` |
| 9 | Telemetry, drift and production evaluation | `labs/C09.1-telemetry-drift-eval` |
| 9 | SLO incident response (burn-rate alerts, postmortem) | `labs/C09.2-incident-response` |
| 10 | Verified canary rollback (Argo Rollouts, golden-set probe) and the privacy and governance gate | `labs/C10.1-canary-rollback` |
| 1-10 | Capstone (intent routing, grounded agent assist, platform controls) | `capstone/` |

## Extension labs for Saudi delivery (90 min each)

Run in the daily buffers or in the capstone integration hours. All data is synthetic.

| Lab | Topic | Folder |
|---|---|---|
| X1 | Air-gapped and on-premises delivery: verified bundles, digest-preserving mirrors | `labs/X1-airgapped-delivery` |
| X2 | Arabic language models: tokenizer fertility, how customers write, Arabic reply quality, ALLaM on an L4 | `labs/X2-arabic-llm` |
| X3 | PDPL compliance as engineering controls: RoPA checks, data subject requests, breach clock | `labs/X3-pdpl-compliance` |

## Repository layout

```
src/mlopslab/        shared package: data, tokenizer, model + ONNX export, metrics,
                     evidence records, reference server, redaction, mock LLM
scripts/             fixtures, asset fetch (pinned Hugging Face revisions), env and version checks
platform/            versions.env (the one version matrix), bootstrap, verify, Helm values,
                     sandbox Terraform, kind config, AIRGAP.md, airgap/ (bundle and load tools)
labs/CXX.Y-*/        one folder per lab: README, code, manifests, reference tools
capstone/            corpus, services, evaluation, governance pack, demo, rubric
evidence/            requirements.yaml (what each lab must record); records land in evidence/<lab>/
tests/               the course self-test (CPU route)
```

## Evidence

Each lab ends with `make evidence-check LAB=C0X.Y`, which fails if a required
record is missing. The capstone's `make evidence` collects every record into
`EVIDENCE.md`, which is what graders open first.

## Versions

`platform/versions.env` is the single version matrix; slides and the lab guide
say "the course version matrix" instead of repeating numbers. A week before
each delivery, run `python scripts/check_versions.py` (needs GitHub access).

## Before each delivery (instructor)

1. `python scripts/check_versions.py`; update pins in a reviewed change.
2. CI (`.github/workflows/course-selftest.yml`) green on main: lint, kubeconform,
   Kyverno tests, Helm lint, Terraform validate, pytest, fixture and corpus
   reproducibility.
3. GPU dry run on one sandbox: `platform/bootstrap.sh`, `verify-platform.sh`,
   then the GPU steps of C01.1, C05.1, C06.1, C06.2 and C07.1 (the labs whose
   GPU path differs most from the CPU path).
4. Park the sandbox node groups between course days (`platform/terraform/sandbox/README.md`).

## What is tested where

| Checked automatically (CPU self-test and CI) | Checked only by the instructor GPU dry run |
|---|---|
| all Python lab code on the CPU route, fixtures, gates, simulators, contracts, gateway, consumer, RAG retrieval and the per-language gate, governance checks and gate, stream landing, DVC restore, edge node, soak summary, benchmark comparability | GPU Operator, MIG/time-slicing, DCGM metrics, TensorRT lane, Triton and KServe on GPU, vLLM, DeepStream pipeline, EKS Terraform apply, the Kafka route of the C02.1 stream step, the in-cluster KServe benchmark |
| Kubernetes manifests (kubeconform), Kyverno policies, Helm chart schema | Argo CD sync and self-heal timing, Argo Rollouts with the Gateway API plugin on a live cluster |

## Licence and data

Synthetic data and the ICOP corpus are generated by this repository and may be
reused. Optional public assets (banking77, DistilBERT, Qwen3-0.6B, bge-m3) are
downloaded by `scripts/fetch_assets.py` under their own licences, recorded in
`assets/ASSETS.lock.json`.
