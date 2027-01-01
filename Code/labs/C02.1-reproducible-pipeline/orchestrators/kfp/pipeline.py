#!/usr/bin/env python3
# Tahakom MLOps course v6.5
"""Kubeflow Pipelines v2 version of the same four steps.

    export COURSE_IMAGE=<registry>/mlops-labs@sha256:...   # never a tag
    python orchestrators/kfp/pipeline.py --compile intent_pipeline.yaml
    python orchestrators/kfp/pipeline.py --submit --host http://localhost:8888 --fail-once transform

Each component runs the course image and calls the *same* functions as the
local runner, so the comparison is about orchestration only. The work volume
(PVC c021-work) keeps the content-addressed step cache and the fail-once flag
across retried pods.
"""
# No `from __future__ import annotations`: KFP reads real type objects from signatures.

import argparse
import os

from kfp import compiler, dsl

try:
    from kfp import kubernetes
except ImportError:  # the PVC mount lives in a separate package
    raise SystemExit("kfp-kubernetes is missing: pip install kfp-kubernetes") from None

IMAGE = os.environ.get("COURSE_IMAGE", "registry.example.com/mlops-labs@sha256:" + "0" * 64)
STEPS = "/course/labs/C02.1-reproducible-pipeline/pipeline"
WORK = "/work"


@dsl.component(base_image=IMAGE)
def validate_op(raw: str, fail_once: str, validated: dsl.Output[dsl.Dataset]) -> str:
    import os
    import shutil
    import sys

    sys.path.insert(0, "/course/labs/C02.1-reproducible-pipeline/pipeline")
    os.environ["FAIL_ONCE"] = fail_once
    import steps

    r = steps.validate(raw, "/work")
    shutil.copy(r.outputs["validated"], validated.path)
    validated.metadata.update({"digest": r.digests["validated"], "cache_key": r.cache_key, **r.metrics})
    return r.digests["validated"]


@dsl.component(base_image=IMAGE)
def transform_op(validated: dsl.Input[dsl.Dataset], fail_once: str, seed: int,
                 features: dsl.Output[dsl.Dataset]) -> str:
    import os
    import shutil
    import sys

    sys.path.insert(0, "/course/labs/C02.1-reproducible-pipeline/pipeline")
    os.environ["FAIL_ONCE"] = fail_once
    import steps

    r = steps.transform(validated.path, "/work", seed=seed)
    shutil.copy(r.outputs["features"], features.path)
    features.metadata.update({"digest": r.digests["features"], "cache_key": r.cache_key, **r.metrics})
    return r.digests["features"]


@dsl.component(base_image=IMAGE)
def train_op(features: dsl.Input[dsl.Dataset], fail_once: str, epochs: int, lr: float, seed: int,
             model: dsl.Output[dsl.Model]) -> str:
    import os
    import shutil
    import sys

    sys.path.insert(0, "/course/labs/C02.1-reproducible-pipeline/pipeline")
    os.environ["FAIL_ONCE"] = fail_once
    import steps

    r = steps.train(features.path, "/work", epochs=epochs, lr=lr, seed=seed)
    shutil.copy(r.outputs["model"], model.path)
    model.metadata.update({"digest": r.digests["model"], "framework": "torch", **r.metrics})
    return r.digests["model"]


@dsl.component(base_image=IMAGE)
def evaluate_op(features: dsl.Input[dsl.Dataset], model: dsl.Input[dsl.Model], fail_once: str,
                metrics: dsl.Output[dsl.Metrics]) -> float:
    import os
    import sys

    sys.path.insert(0, "/course/labs/C02.1-reproducible-pipeline/pipeline")
    os.environ["FAIL_ONCE"] = fail_once
    import steps

    r = steps.evaluate(features.path, model.path, "/work")
    for k, v in r.metrics.items():
        metrics.log_metric(k, v)
    return float(r.metrics["val_macro_f1"])


def _harden(task, cpu: str = "1", memory: str = "2Gi"):
    task.set_retry(num_retries=2, backoff_duration="30s", backoff_factor=2.0)
    task.set_cpu_request(cpu).set_memory_request(memory).set_memory_limit(memory)
    task.set_caching_options(enable_caching=True)
    kubernetes.mount_pvc(task, pvc_name="c021-work", mount_path=WORK)
    return task


@dsl.pipeline(name="c021-intent-pipeline", description="validate -> transform -> train -> evaluate")
def intent_pipeline(raw: str = "/course/data/fixtures/train.parquet", epochs: int = 3, lr: float = 3e-3,
                    seed: int = 0, fail_once: str = ""):
    v = _harden(validate_op(raw=raw, fail_once=fail_once))
    t = _harden(transform_op(validated=v.outputs["validated"], fail_once=fail_once, seed=seed))
    # The model is tiny: 1 CPU / 1 GiB (measured run) fits next to the full CPU-route platform on a
    # 16 GB laptop; a 4 GiB request stays Pending there ("Insufficient memory") and the run never ends.
    m = _harden(train_op(features=t.outputs["features"], fail_once=fail_once, epochs=epochs, lr=lr, seed=seed),
                cpu="1", memory="1Gi")
    _harden(evaluate_op(features=t.outputs["features"], model=m.outputs["model"], fail_once=fail_once))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--compile", metavar="OUT")
    ap.add_argument("--submit", action="store_true")
    ap.add_argument("--host", default="http://localhost:8888")
    ap.add_argument("--fail-once", default="")
    a = ap.parse_args()
    if a.compile:
        compiler.Compiler().compile(intent_pipeline, a.compile)
        print(f"compiled {a.compile} with image {IMAGE}")
    if a.submit:
        import kfp

        client = kfp.Client(host=a.host)
        run = client.create_run_from_pipeline_func(intent_pipeline, arguments={"fail_once": a.fail_once},
                                                   experiment_name="c021")
        print("run id:", run.run_id)


if __name__ == "__main__":
    main()
