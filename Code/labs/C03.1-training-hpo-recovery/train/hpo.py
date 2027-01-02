#!/usr/bin/env python3
# Tahakom MLOps course v6.7
"""Parallel, audited hyperparameter search with Optuna + nested MLflow runs.

Two workers on one study (run each in its own terminal or pod):
    python train/hpo.py search --study c031 --trials 6 --worker 1 &
    python train/hpo.py search --study c031 --trials 6 --worker 2 &
Then:
    python train/hpo.py confirm --study c031 --seeds 1 2 3     # selection optimism check
    python train/hpo.py export  --study c031                   # freeze baseline + selected candidates

Storage: a journal file (safe for parallel local workers) by default, or the
course PostgreSQL in the cluster:
    --storage postgresql+psycopg2://mlops:$PGPASSWORD@postgres.mlops:5432/optuna

The final test split is never read here: search on validation, test in C03.2.
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time
from pathlib import Path

import optuna
import torch
from sqlalchemy.exc import SQLAlchemyError

sys.path.insert(0, str(Path(__file__).parent))
from core import DEFAULTS, train_tiny  # noqa: E402

from mlopslab.data import frame_digest, load_split  # noqa: E402
from mlopslab.evidence import record  # noqa: E402
from mlopslab.model import export_onnx  # noqa: E402
from mlopslab.tracking import setup_mlflow  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
MAX_EPOCHS = 4
SAMPLER_SEED = 42


def storage(url: str | None):
    if url:
        for attempt in range(5):   # two workers on an empty database race to create its tables: the loser retries
            try:
                return optuna.storages.RDBStorage(url)
            except (SQLAlchemyError, optuna.exceptions.StorageInternalError):
                if attempt == 4:
                    raise
                time.sleep(1 + attempt)
    path = ROOT / "data" / "work" / "optuna-journal.log"
    path.parent.mkdir(parents=True, exist_ok=True)
    return optuna.storages.JournalStorage(optuna.storages.journal.JournalFileBackend(str(path)))


def space(trial: optuna.Trial) -> dict:
    return {
        "lr": trial.suggest_float("lr", 1e-4, 2e-2, log=True),
        "dropout": trial.suggest_float("dropout", 0.0, 0.4),
        "dim": trial.suggest_categorical("dim", [48, 96, 160]),
        "weight_decay": trial.suggest_float("weight_decay", 1e-5, 1e-1, log=True),
    }


def data():
    fx = ROOT / "data" / "fixtures"
    return load_split("train", fx), load_split("val", fx)


def cmd_search(a) -> None:
    torch.set_num_threads(1)
    mlflow = setup_mlflow("c03-hpo")
    train_df, val_df = data()
    study = optuna.create_study(
        study_name=a.study, storage=storage(a.storage), direction="maximize", load_if_exists=True,
        sampler=optuna.samplers.TPESampler(seed=SAMPLER_SEED + a.worker),
        pruner=optuna.pruners.HyperbandPruner(min_resource=1, max_resource=MAX_EPOCHS, reduction_factor=2),
    )
    tags = {"study": a.study, "optuna.version": optuna.__version__, "data.train_digest": frame_digest(train_df),
            "data.val_digest": frame_digest(val_df), "sampler": f"TPESampler(seed={SAMPLER_SEED}+worker)",
            "pruner": "Hyperband(1..4, eta=2)"}
    with mlflow.start_run(run_name=f"{a.study}-worker{a.worker}", tags=tags):
        def objective(trial: optuna.Trial) -> float:
            params = space(trial)
            with mlflow.start_run(run_name=f"trial-{trial.number}", nested=True,
                                  tags={**tags, "trial": str(trial.number), "worker": str(a.worker)}):
                mlflow.log_params(params)

                def report(epoch, f1):
                    mlflow.log_metric("val_macro_f1", f1, step=epoch)
                    trial.report(f1, epoch)
                    if trial.should_prune():
                        mlflow.set_tag("state", "pruned")
                        raise optuna.TrialPruned()

                _, res = train_tiny(params, train_df, val_df, epochs=MAX_EPOCHS, seed=0, report=report)
                mlflow.set_tag("state", "complete")
                return res["val_macro_f1"]

        study.optimize(objective, n_trials=a.trials)
    print(f"worker {a.worker} done; study has {len(study.trials)} trials, best {study.best_value:.4f}")


def cmd_confirm(a) -> None:
    study = optuna.load_study(study_name=a.study, storage=storage(a.storage))
    train_df, val_df = data()
    best = study.best_trial
    scores = []
    for s in a.seeds:
        _, res = train_tiny(best.params, train_df, val_df, epochs=MAX_EPOCHS, seed=s)
        scores.append(res["val_macro_f1"])
        print(f"seed {s}: {res['val_macro_f1']:.4f}")
    states = [t.state.name for t in study.trials]
    payload = {
        "study_name": a.study, "n_trials": len(study.trials),
        "states": {k: states.count(k) for k in set(states)},
        "best_params": best.params, "best_trial": best.number, "best_value": round(best.value, 4),
        "confirmation_runs": {"seeds": a.seeds, "scores": scores, "mean": round(statistics.mean(scores), 4),
                              "stdev": round(statistics.pstdev(scores), 4)},
        "selection_optimism": round(best.value - statistics.mean(scores), 4),
        "sampler_seed": SAMPLER_SEED, "optuna_version": optuna.__version__,
    }
    print(json.dumps(payload, indent=2))
    record("C03.1", "hpo_study", payload)


def cmd_export(a) -> None:
    """Freeze two candidates for C03.2 with full lineage."""
    mlflow = setup_mlflow("c03-candidates")
    study = optuna.load_study(study_name=a.study, storage=storage(a.storage))
    train_df, val_df = data()
    out = ROOT / "artifacts" / "candidates"
    ids = {}
    for name, params in [("baseline", {}), ("selected", study.best_trial.params)]:
        model, res = train_tiny(params, train_df, val_df, epochs=MAX_EPOCHS, seed=0)
        d = out / name
        d.mkdir(parents=True, exist_ok=True)
        torch.save(model.state_dict(), d / "model.pt")
        export_onnx(model, str(d / "model.onnx"))
        with mlflow.start_run(run_name=f"candidate-{name}") as run:
            mlflow.log_params({**DEFAULTS, **params})
            mlflow.log_metric("val_macro_f1", res["val_macro_f1"])
            mlflow.set_tags({"candidate": name, "study": a.study, "data.train_digest": frame_digest(train_df),
                             "data.val_digest": frame_digest(val_df)})
            info = mlflow.pytorch.log_model(model, name="model", serialization_format="pickle")
            mlflow.log_artifact(str(d / "model.onnx"), artifact_path="onnx")
        meta = {"candidate": name, "params": {**DEFAULTS, **params}, "val_macro_f1": res["val_macro_f1"],
                "run_id": run.info.run_id, "model_id": info.model_id,
                "model_uri": f"models:/{info.model_id}", "train_digest": frame_digest(train_df),
                "val_digest": frame_digest(val_df)}
        (d / "meta.json").write_text(json.dumps(meta, indent=2))
        ids[name] = meta
        print(f"{name:9} F1={res['val_macro_f1']:.4f}  run={run.info.run_id}  model_id={info.model_id}")
    record("C03.1", "candidates", ids)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--storage", default=os.environ.get("OPTUNA_STORAGE"))
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search")
    s.add_argument("--study", default="c031")
    s.add_argument("--trials", type=int, default=6)
    s.add_argument("--worker", type=int, default=1)
    c = sub.add_parser("confirm")
    c.add_argument("--study", default="c031")
    c.add_argument("--seeds", type=int, nargs="+", default=[1, 2, 3])
    e = sub.add_parser("export")
    e.add_argument("--study", default="c031")
    a = ap.parse_args()
    optuna.logging.set_verbosity(optuna.logging.WARNING)
    {"search": cmd_search, "confirm": cmd_confirm, "export": cmd_export}[a.cmd](a)


if __name__ == "__main__":
    main()
