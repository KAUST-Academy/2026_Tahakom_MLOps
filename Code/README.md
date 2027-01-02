# Production MLOps - Labs, Code and Capstone (v6.7 - January 2027)

Everything a learner runs during the 10-day course: 20 required labs (C10.2 is
the capstone demonstration), 3 extension labs, the shared
`mlopslab` package, the platform bootstrap for the cloud sandbox, and the
capstone. The lab guide (PDF) explains each lab; this repository is what the
guide's commands run against.

All data is synthetic and deterministic (ICOP, a fictional bank-and-telco
support centre, English and Arabic), so every team sees the same numbers and
the reference answers in the instructor notes hold.

## Lab alignment with the 6.4 teaching deck

Start at `Code/` for the commands in the lab slides. Follow the matching README for prerequisites and choose a single route per experiment. Use separate terminals where indicated. Run evidence checks from `Code/`. For the GitHub Actions lab, publish the contents of `Code/` at the root of a separate team fork.

The stream producer reports enqueued, delivered, failed and outstanding records separately. The consumer validates prediction count and order (IDs when returned), republishes incomplete batches with a retry count and routes a third failed attempt to the dead-letter topic. It commits only after all deliveries succeed. Restart failed consumers with the same group. Deduplicate replayed outputs by message ID. Run the offline regression checks with `python -m unittest discover -s tests -p test_stream_delivery.py`.

## Fixes after the dry run (December 2026)

Every lab was run on the CPU route (macOS, Docker, kind) before delivery. Fixed:

- Platform: the scripts are executable; `platform/bootstrap.sh` runs on macOS's
  bash 3.2, installs KServe 0.20's CRDs before KServe, and creates the PostgreSQL
  secret, the `observability` namespace and the `eg` GatewayClass; MLflow accepts
  in-cluster clients and uses half the memory; the CPU route has one local
  registry (`platform/kind/local-registry.sh`); the kind ingress moved to host
  port 8088 so it no longer clashes with the labs' servers on 8080.
- Labs that crashed or gave wrong results: C02.2 lost its quarantine evidence
  after a repair; FSDP2 crashed on macOS and peak memory read 1024 times too high
  (C03.1); C08.1's ingress returned 500 when the predictor stopped; X3's PII scan
  matched the timestamp in every log line; `make -C capstone train` failed on a
  fresh checkout; C10.1's cluster route aborted every release, even a clean one;
  C09.2's injections failed the chart's schema; C08.2's `break_metric.sh` could not
  restore the query; X1's bundle shipped the participant's signing key.
- Evidence: records no longer say `measured` for steps that did not run (C01.2,
  C06.1, C06.2, C07.2, C08.1, X2, the capstone soak); placeholder CI run URLs are
  refused (C04.1); labs no longer overwrite each other's records (C08.2, C09.1, X3).
- READMEs: prerequisites from earlier labs, with a fallback command; the macOS
  form of Linux-only commands; how to stop the servers a lab starts; expected
  results that match the output.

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
| **CPU** | a laptop or a CPU VM with 16 GB of RAM, Python 3.11+, Docker (10 GB of memory and about 30 GB of free disk for Docker); `kind` and the [tools below](#tools) for the cluster steps | every concept, gate and evidence record, with a tiny intent model and teaching doubles (mock LLM, fake GPU capacity, recorded DCGM trace) |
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
source .venv/bin/activate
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

# CPU route (details, ports and the Docker 29 image workaround: platform/kind/README.md)
kind create cluster --config platform/kind/cluster.yaml
platform/kind/local-registry.sh          # the course-wide registry on localhost:5001
platform/kind/fake-gpus.sh
platform/bootstrap.sh --cpu && platform/verify-platform.sh
export REGISTRY=localhost:5001           # in every shell you use for the labs
```

The full CPU platform uses about 8.5 GB of Docker's memory and about 19 GB of its disk
(27 GB once C02.1 builds the course image; Docker Desktop: Settings > Resources). The bootstrap
pulls the images from github.com, ghcr.io, quay.io, docker.io and
registry.k8s.io (15-25 minutes on a good connection). The cluster's ingress is
published on host port 8088, because the labs run their own servers on 8080.

C08.2, C09.2 and C10.1 deploy the serving chart, which needs the `icop-intent`
model versions in the cluster's MLflow and, for C08.2 and C09.2, the C04.2
staging release. On a cluster where C04.1 and C04.2 did not run that way (for
example a fresh kind cluster), `scripts/seed_cluster_model.py` registers the
versions and `scripts/staging_release.sh` installs the release without Argo CD;
both explain their usage at the top.

## Tools

`make venv` installs every Python dependency. The cluster steps also need these
command-line tools on your `PATH` (versions as tested; the ones that match a
platform component follow `platform/versions.env`):

| Tool | Version | Used in |
|---|---|---|
| Docker | 25+ (Docker Desktop: 10 GB memory or more, about 30 GB free disk) | image builds, the kind cluster |
| kind | v0.30.0 | the CPU-route cluster |
| kubectl | v1.34 | every cluster step |
| helm | v3.19 | bootstrap, C04.2, C09.2 |
| jq, yq (mikefarah) | jq 1.7, yq v4.47 | C01.1 and several READMEs |
| k6 | v1.3 | C10.1, capstone soak on the cluster |
| terraform | 1.13.0 | C04.2 |
| argocd CLI | v3.5.0 | C04.2 |
| kyverno CLI | v1.18.0 | C04.2 |
| kubectl-argo-rollouts | v1.9.0 | C10.1 |
| crane | v0.20 | C04.2, X1 |
| cosign | v3.1 | C04.2 |
| trivy | v0.76 | C04.2 |
| ct (chart-testing) | v3.15 | C04.2 (uses yamale and yamllint from `make venv`) |
| act | latest | C04.1 offline route only |
| llama.cpp `llama-server` | see the C07.1 README | C07.1, C07.2 and the capstone assistant with a real LLM on the CPU route |
| kcat | latest | C06.2, GPU route only |

## Schedule (5 hours of lab time per day)

Two labs of about 2 hours each, then a 30-minute capstone thread; the rest is
buffer for setup problems and discussion. Day 10 is one lab plus the capstone
demo. (In a 09:00-16:00 day, each lab has 90 minutes and the capstone thread 15:
see the course timetable.)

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
