#!/usr/bin/env python3
# Tahakom MLOps course v6.7
"""One active-learning round, measured against random labelling at the same budget.

    python active/al_round.py --budget 200 --record

Production traffic has shifted (``replay_shifted``: more Arabic, more typos).
You can afford ``--budget`` human labels. The round:

1. score the shifted pool with the current model (``artifacts/candidates/baseline``);
2. pick the budget two ways from the same pool: uncertainty sampling with a
   per-intent cap and a random slice (``capstone/tools/select_for_labeling.py``),
   and plain random;
3. "label" the picks (the fixture's labels stand in for the human queue; they
   carry the same 3 % label noise annotators would);
4. retrain from scratch on train + picks, same seed, same epochs, per arm;
5. evaluate on a held-out half of the shifted traffic that neither arm could pick.

The question is not "does active learning work" in general; it is whether it
beats random labelling on this model and this shift by more than seed noise,
which is why ``--seeds`` repeats the retraining and the comparison is paired
per seed. Two outcomes are worth separating: how many current-model errors
each arm puts in front of annotators (selection quality), and how much the
retrained model improves (learning value). They need not agree.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import statistics
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "labs/C03.1-training-hpo-recovery/train"), str(ROOT / "capstone/tools")]

from core import LABEL, predict, tensors, train_tiny  # noqa: E402
from select_for_labeling import select  # noqa: E402

from mlopslab.data import frame_digest, load_split  # noqa: E402
from mlopslab.infer import OnnxIntentModel  # noqa: E402
from mlopslab.metrics import macro_f1, softmax  # noqa: E402

EPOCHS = 4


def halves(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split by a hash of message_id: stable, and independent of the model."""
    h = df.message_id.map(lambda m: int(hashlib.sha256(m.encode()).hexdigest()[:8], 16) % 2)
    return df[h == 0].reset_index(drop=True), df[h == 1].reset_index(drop=True)


def evaluate(model, df: pd.DataFrame) -> dict:
    ids, mask, y = tensors(df)
    pred = predict(model, ids, mask).argmax(1)
    ar = (df.lang == "ar").to_numpy()
    return {"macro_f1": round(macro_f1(y.numpy(), pred), 4),
            "arabic_f1": round(macro_f1(y.numpy()[ar], pred[ar]), 4)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=str(ROOT / "artifacts/candidates/baseline/model.onnx"))
    ap.add_argument("--budget", type=int, default=200)
    ap.add_argument("--per-intent", type=int, default=25)
    ap.add_argument("--random-share", type=float, default=0.2)
    ap.add_argument("--seeds", type=int, nargs="+", default=[0, 1])
    ap.add_argument("--record", action="store_true")
    a = ap.parse_args(argv)

    data = ROOT / "data" / "fixtures"
    train, val = load_split("train", data), load_split("val", data)
    pool, holdout = halves(load_split("replay_shifted", data))
    onnx = OnnxIntentModel(a.model)
    probs = softmax(np.concatenate([onnx.logits(pool.text.iloc[i:i + 512].tolist())
                                    for i in range(0, len(pool), 512)]))
    wrong = probs.argmax(1) != pool.intent.map(LABEL).to_numpy()

    al_idx, n_unc = select(probs, a.budget, a.per_intent, a.random_share)
    rnd_idx = np.random.default_rng(42).choice(len(pool), size=a.budget, replace=False)
    arms = {"active": al_idx, "random": rnd_idx}
    picks = {k: {"n": len(v), "model_errors_found": int(wrong[v].sum()),
                 "arabic_share": round(float((pool.lang.iloc[v] == "ar").mean()), 3)} for k, v in arms.items()}
    print(f"pool {len(pool)}, holdout {len(holdout)}; model errors in pool {int(wrong.sum())}")
    for k, v in picks.items():
        print(f"  {k:7s} picks: {v['model_errors_found']} of {v['n']} are current-model errors, "
              f"Arabic share {v['arabic_share']}")

    results = {k: [] for k in ["no_new_labels", *arms]}
    for seed in a.seeds:
        base, _ = train_tiny({}, train, val, epochs=EPOCHS, seed=seed)
        results["no_new_labels"].append(evaluate(base, holdout))
        for k, idx in arms.items():
            m, _ = train_tiny({}, pd.concat([train, pool.iloc[idx]], ignore_index=True), val, epochs=EPOCHS, seed=seed)
            results[k].append(evaluate(m, holdout))
        print(f"seed {seed}: " + ", ".join(f"{k} {v[-1]['macro_f1']:.4f}" for k, v in results.items()))

    def mean(k, f):
        return round(statistics.mean(r[f] for r in results[k]), 4)

    summary = {k: {"macro_f1": mean(k, "macro_f1"), "arabic_f1": mean(k, "arabic_f1"),
                   "per_seed": [r["macro_f1"] for r in results[k]]} for k in results}
    gain_al = summary["active"]["macro_f1"] - summary["no_new_labels"]["macro_f1"]
    gain_rnd = summary["random"]["macro_f1"] - summary["no_new_labels"]["macro_f1"]
    paired = [round(x - y, 4) for x, y in zip(summary["active"]["per_seed"], summary["random"]["per_seed"])]
    spread = max(max(v["per_seed"]) - min(v["per_seed"]) for v in summary.values())
    if min(paired) > 0 and statistics.mean(paired) > 0.005:
        verdict = "active beats random on every seed: spend the labelling budget this way"
    else:
        verdict = ("no retraining gain over random beyond seed noise; the selection still finds "
                   f"{picks['active']['model_errors_found']} vs {picks['random']['model_errors_found']} "
                   "current-model errors, which is what error analysis and label QA need")
    out = {"pool": "replay_shifted", "pool_digest": frame_digest(pool), "holdout_rows": len(holdout),
           "budget": a.budget, "uncertain_picks": n_unc, "picks": picks, "epochs": EPOCHS, "seeds": a.seeds,
           "results": summary, "gain_active": round(gain_al, 4), "gain_random": round(gain_rnd, 4),
           "paired_delta_active_minus_random": paired,
           "seed_spread": round(spread, 4), "verdict": verdict, "label_source": "fixture labels (3 % noise)"}
    print(json.dumps(out, indent=1))
    if a.record:
        from mlopslab.evidence import record

        record("C03.2", "active_learning", out, route="cpu")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
