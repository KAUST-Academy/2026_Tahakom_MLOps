# Tahakom MLOps course v6.6
# Capstone entry points (run from the repository root: make -C capstone <target>).
# M1 asks that `make up` and `make verify-platform` pass in under 15 minutes on a fresh checkout.
ROOT := $(abspath ..)
# The repository venv (make venv). Override with PY=... (e.g. PY=$PWD/.venv-feast/bin/python make -C capstone features).
PY ?= $(firstword $(wildcard $(ROOT)/.venv/bin/python) python3)
NS ?= team-a-staging

.PHONY: help up verify-platform corpus features pipeline train evaluate serve assist replay consume rag-eval soak drift label-queue evidence governance

help:
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | sed 's/:.*##/\t/'

up: ## install add-ons and hand the cluster to Argo CD (app of apps)
	$(ROOT)/platform/bootstrap.sh
	kubectl create namespace $(NS) --dry-run=client -o yaml | kubectl apply -f -   # the team project may not create it
	kubectl apply -f $(ROOT)/labs/C04.2-gpu-infrastructure-delivery/argocd/project.yaml
	kubectl apply -f deploy/argocd/app-of-apps.yaml

verify-platform: ## M1 acceptance
	$(ROOT)/platform/verify-platform.sh

corpus: ## regenerate the policy corpus and Q/A set (deterministic)
	$(PY) rag/make_corpus.py

ifeq ($(origin PY),file)
features: PY = $(ROOT)/.venv-feast/bin/python
endif
features: ## M2: customer feature table, feast apply + materialize, offline/online parity (needs requirements/feast.txt)
	$(PY) features/make_customer_features.py
	$(PY) features/parity_test.py --record --lab C10.2

pipeline: ## M2: validated data -> features -> train -> evaluate (C02.1 steps)
	$(PY) $(ROOT)/labs/C02.1-reproducible-pipeline/pipeline/run_local.py

train: ## M2: candidates with lineage (C03.1): a short HPO search into the "capstone" study, then export
	$(PY) $(ROOT)/labs/C03.1-training-hpo-recovery/train/hpo.py search --study capstone --trials $(or $(TRIALS),4) --worker 1
	$(PY) $(ROOT)/labs/C03.1-training-hpo-recovery/train/hpo.py export --study capstone

evaluate: ## M2/M3: evaluation report and gate (C03.2)
	$(PY) $(ROOT)/labs/C03.2-candidate-evaluation/eval/evaluate.py --out results/eval
	$(PY) $(ROOT)/labs/C03.2-candidate-evaluation/gate/apply_gate.py --report results/eval/report.json \
	  --rule $(ROOT)/labs/C03.2-candidate-evaluation/gate/acceptance_rule.yaml

serve: ## local reference server (cluster: Argo CD syncs deploy/serving)
	cd $(ROOT) && MODEL_PATH=artifacts/candidates/baseline/model.onnx $(PY) -m uvicorn mlopslab.serve:app --port 8080

assist: ## agent-assist drafting service (LLM_URL must point at vLLM, llama-server or the mock)
	cd $(ROOT) && $(PY) -m uvicorn capstone.services.assist:app --port 8200

replay: ## event path producer (KAFKA_BOOTSTRAP)
	cd $(ROOT) && $(PY) -m capstone.services.stream replay --rate 50 --burst 200 --seconds 120

consume: ## event path consumer (KAFKA_BOOTSTRAP, MODEL_URL)
	cd $(ROOT) && $(PY) -m capstone.services.stream consume

rag-eval: ## M5 RAG gate, 76 Q/A (39 Arabic): per-language hit@3, fact correctness, reply language, guardrails (MOCK=1 with the mock LLM)
	$(PY) eval/rag_eval.py --assist http://localhost:8200 --record $(if $(MOCK),--label demonstrated,)

soak: ## M5 reliability: 30-minute open-loop soak at 50 req/s against the SLO (URL=..., DISRUPTION="what you did half way", or DISRUPTION=none)
	@test -n "$(strip $(DISRUPTION))" || { echo "Set DISRUPTION to the observed event or none for a baseline"; exit 2; }
	$(PY) tools/soak_report.py --url $(or $(URL),http://localhost:8080) --rps 50 --minutes 30 --record \
	  $(if $(DISRUPTION),--disruption "$(DISRUPTION)",) $(if $(EVENT),--event "$(EVENT)",)

label-queue: ## M5: active learning, uncertain + random messages for human labelling
	$(PY) tools/select_for_labeling.py --model $(ROOT)/artifacts/candidates/baseline/model.onnx --out results/label_queue.parquet

drift: ## M5: drift and realized quality on the shifted replay
	$(PY) $(ROOT)/labs/C09.1-telemetry-drift-eval/drift/drift_report.py --current replay_shifted --record

governance: ## M6: governance pack completeness
	$(PY) governance/check_pack.py --model-card docs/model_card.md

evidence: ## M7: the evidence index graders open first
	$(PY) tools/evidence_index.py
