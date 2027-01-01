# Tahakom MLOps course v6.5
# Course-wide entry points. Each lab README lists its own targets too.
PY ?= python3
VENV ?= .venv
ACT = . $(VENV)/bin/activate &&
LAB ?=

.PHONY: help venv venv-gpu venv-feast fixtures check-env test test-fast lint evidence-check selftest clean

help:
	@echo "make venv            create .venv with the CPU route (requirements/dev.txt, includes DVC)"
	@echo "make venv-feast      create .venv-feast for the Feast steps (Feast pins its own pandas)"
	@echo "make fixtures        generate deterministic data under data/fixtures"
	@echo "make check-env       print which route (CPU/GPU) and tools this machine has"
	@echo "make test-fast       run the CPU self-tests (about 3 minutes)"
	@echo "make test            run every CPU self-test, including slow ones"
	@echo "make evidence-check LAB=C03.1   verify a lab's evidence records are complete"
	@echo "make lint            ruff + yamllint over code and manifests"

venv:
	$(PY) -m venv $(VENV)
	$(ACT) pip install -U pip && pip install -r requirements/dev.txt && pip install -e .

venv-feast:
	$(PY) -m venv .venv-feast
	.venv-feast/bin/pip install -U pip && .venv-feast/bin/pip install -r requirements/feast.txt -e .

venv-gpu: venv
	$(ACT) pip uninstall -y onnxruntime && pip install -r requirements/gpu.txt

fixtures:
	$(ACT) $(PY) scripts/make_fixtures.py

check-env:
	$(ACT) $(PY) scripts/check_env.py

test-fast: fixtures
	$(ACT) pytest -m "not slow and not gpu"

test: fixtures
	$(ACT) pytest -m "not gpu"

lint:
	$(ACT) ruff check src scripts labs capstone tests
	$(ACT) yamllint -c .yamllint.yaml platform labs capstone
	$(ACT) python scripts/check_doc_commands.py

evidence-check:
	@test -n "$(LAB)" || (echo "usage: make evidence-check LAB=C01.1" && exit 2)
	$(ACT) $(PY) -m mlopslab.evidence $(LAB)

clean:
	rm -rf data/fixtures/*.parquet mlruns .pytest_cache build dist
