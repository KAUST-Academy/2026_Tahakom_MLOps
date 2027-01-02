#!/usr/bin/env python3
# Tahakom MLOps course v6.7
"""Evaluate two frozen candidates on the same frozen test set.

    python eval/evaluate.py --baseline ../../artifacts/candidates/baseline \
                            --candidate ../../artifacts/candidates/selected --out report/

Writes report/predictions.parquet (per item, both models), report/report.json,
report/reliability.png, and logs everything to MLflow (experiment c03-evaluation),
including mlflow.models.evaluate results for both candidates.
"""
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from mlopslab import INTENTS  # noqa: E402
from mlopslab.data import file_digest, frame_digest, load_split  # noqa: E402
from mlopslab.infer import OnnxIntentModel  # noqa: E402
from mlopslab.metrics import (  # noqa: E402
    bootstrap_ci,
    ece,
    fit_temperature,
    paired_bootstrap_delta,
    softmax,
)
from mlopslab.tracking import setup_mlflow  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
LABEL = {k: i for i, k in enumerate(INTENTS)}
SLICES = {"lang": ["en", "ar"], "channel": ["app", "web", "call_transcript"]}


# ---- CheckList-style invariance perturbations ---------------------------------
def typo(t: str, rng: random.Random) -> str:
    if len(t) < 6:
        return t
    i = rng.randrange(1, len(t) - 2)
    return t[:i] + t[i + 1] + t[i] + t[i + 2:]


def courtesy(t: str, rng: random.Random) -> str:
    return rng.choice(["hi, ", "hello team, ", "السلام عليكم "]) + t


def arabic_diacritics(t: str, rng: random.Random) -> str:
    # Insert fatha/tatweel inside Arabic words: the normalizer must make this a no-op.
    return "".join(c + ("َ" if "ء" <= c <= "ي" and rng.random() < 0.3 else "") for c in t)


PERTURB = {"typo": typo, "courtesy_prefix": courtesy, "arabic_diacritics": arabic_diacritics}


def invariance(model: OnnxIntentModel, texts: list[str], base_pred: np.ndarray, seed: int = 0) -> dict:
    out = {}
    for name, fn in PERTURB.items():
        rng = random.Random(seed)
        pert = [fn(t, rng) for t in texts]
        changed = np.array([p != t for p, t in zip(pert, texts)])
        pred = model.logits(pert).argmax(1)
        flips = (pred != base_pred) & changed
        out[name] = {"applied": int(changed.sum()), "flip_rate": round(float(flips.sum() / max(changed.sum(), 1)), 4)}
    return out


def evaluate_one(name: str, path: Path, test: pd.DataFrame, val: pd.DataFrame) -> tuple[dict, np.ndarray]:
    model = OnnxIntentModel(path / "model.onnx")
    meta = json.loads((path / "meta.json").read_text())
    y = test.intent.map(LABEL).to_numpy()
    logits = model.logits(test.text.tolist())
    pred = logits.argmax(1)
    point, lo, hi = bootstrap_ci(y, pred)
    slices = {}
    for col, values in SLICES.items():
        for v in values:
            m = (test[col] == v).to_numpy()
            p, lo_, hi_ = bootstrap_ci(y[m], pred[m], n=500)
            slices[f"{col}={v}"] = {"n": int(m.sum()), "macro_f1": round(p, 4), "ci": [round(lo_, 4), round(hi_, 4)]}
    # calibration: fit T on validation (never on test), report on test
    vy = val.intent.map(LABEL).to_numpy()
    temp = fit_temperature(model.logits(val.text.tolist()), vy)
    calib = {"ece_before": round(ece(softmax(logits), y), 4), "temperature": round(temp, 3),
             "ece_after": round(ece(softmax(logits, temp), y), 4)}
    robust = invariance(model, test.text.tolist(), pred)
    report = {"name": name, "model_digest": model.digest, "run_id": meta["run_id"], "model_id": meta["model_id"],
              "overall": {"macro_f1": round(point, 4), "ci": [round(lo, 4), round(hi, 4)], "n": len(y)},
              "slices": slices, "calibration": calib, "robustness": robust, "params": meta["params"]}
    return report, logits


def reliability_plot(entries: list[tuple[str, np.ndarray, np.ndarray, float]], out: Path) -> None:
    fig, ax = plt.subplots(figsize=(5, 5))
    ax.plot([0, 1], [0, 1], "--", color="grey", lw=1)
    for label, logits, y, t in entries:
        for temp, style in [(1.0, "-"), (t, ":")]:
            p = softmax(logits, temp)
            conf, correct = p.max(1), (p.argmax(1) == y)
            bins = np.linspace(0, 1, 11)
            idx = np.digitize(conf, bins) - 1
            xs, ys = [], []
            for b in range(10):
                m = idx == b
                if m.sum() > 10:
                    xs.append(conf[m].mean())
                    ys.append(correct[m].mean())
            ax.plot(xs, ys, style, marker="o", ms=3, label=f"{label} T={temp:.2f}")
    ax.set_xlabel("confidence")
    ax.set_ylabel("accuracy")
    ax.set_title("Reliability (test set)")
    ax.legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(out, dpi=120)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--baseline", default=str(ROOT / "artifacts/candidates/baseline"))
    ap.add_argument("--candidate", default=str(ROOT / "artifacts/candidates/selected"))
    ap.add_argument("--out", default="report")
    a = ap.parse_args()
    for d in (a.baseline, a.candidate):
        if not Path(d).exists():
            raise SystemExit(f"missing candidate {d}: run C03.1 Step 4 first (python train/hpo.py export --study c031 "
                             "in labs/C03.1-training-hpo-recovery; see the C03.2 README for the fallback)")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    fx = ROOT / "data" / "fixtures"
    test, val = load_split("test", fx), load_split("val", fx)
    y = test.intent.map(LABEL).to_numpy()

    rb, lb = evaluate_one("baseline", Path(a.baseline), test, val)
    rc, lc = evaluate_one("candidate", Path(a.candidate), test, val)
    delta, dlo, dhi = paired_bootstrap_delta(y, lb.argmax(1), lc.argmax(1))
    preds = test[["message_id", "lang", "channel", "intent"]].copy()
    preds["pred_baseline"] = [INTENTS[i] for i in lb.argmax(1)]
    preds["pred_candidate"] = [INTENTS[i] for i in lc.argmax(1)]
    preds.to_parquet(out / "predictions.parquet", index=False)
    reliability_plot([("baseline", lb, y, rb["calibration"]["temperature"]),
                      ("candidate", lc, y, rc["calibration"]["temperature"])], out / "reliability.png")

    report = {"test_digest": frame_digest(test), "candidates": {"baseline": rb, "candidate": rc},
              "paired_delta_macro_f1": {"delta": round(delta, 4), "ci": [round(dlo, 4), round(dhi, 4)]},
              "predictions_digest": file_digest(out / "predictions.parquet")}
    (out / "report.json").write_text(json.dumps(report, indent=2))

    mlflow = setup_mlflow("c03-evaluation")
    with mlflow.start_run(run_name="candidate-vs-baseline") as run:
        mlflow.set_tags({"baseline.run_id": rb["run_id"], "candidate.run_id": rc["run_id"],
                         "data.test_digest": report["test_digest"]})
        results = {}
        for tag, logits in [("baseline", lb), ("candidate", lc)]:
            res = mlflow.models.evaluate(data=pd.DataFrame({"label": y, "pred": logits.argmax(1)}), targets="label",
                                         predictions="pred", model_type="classifier",
                                         evaluator_config={"average": "macro", "label_list": list(range(len(INTENTS))),
                                                           "log_model_explainability": False})
            results[tag] = res
            mlflow.log_metrics({f"{tag}.{k}": v for k, v in res.metrics.items() if isinstance(v, (int, float))})
        mlflow.log_metric("paired_delta_macro_f1", delta)
        # MLflow's built-in gate: an absolute floor. It cannot express non-inferiority with a CI;
        # gate/apply_gate.py applies the full written rule.
        from mlflow.models import MetricThreshold

        try:
            mlflow.validate_evaluation_results(
                candidate_result=results["candidate"], baseline_result=results["baseline"],
                validation_thresholds={"f1_score": MetricThreshold(threshold=0.85, greater_is_better=True)})
            report["mlflow_validation"] = {"passed": True}
        except Exception as exc:  # ModelValidationFailedException
            report["mlflow_validation"] = {"passed": False, "message": str(exc).splitlines()[0][:300]}
        mlflow.log_artifacts(str(out), artifact_path="evaluation")
        report["mlflow_run_id"] = run.info.run_id
    (out / "report.json").write_text(json.dumps(report, indent=2))

    for r in (rb, rc):
        print(f"{r['name']:9} F1 {r['overall']['macro_f1']:.4f} CI {r['overall']['ci']}  "
              f"ar {r['slices']['lang=ar']['macro_f1']:.4f}  ECE {r['calibration']['ece_before']:.3f}->"
              f"{r['calibration']['ece_after']:.3f}  typo flips {r['robustness']['typo']['flip_rate']:.3f}")
    print(f"paired delta (candidate - baseline): {delta:+.4f} CI [{dlo:+.4f}, {dhi:+.4f}]")
    print(f"mlflow.validate_evaluation_results: {report['mlflow_validation']}")


if __name__ == "__main__":
    main()
