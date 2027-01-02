#!/usr/bin/env python3
# Tahakom MLOps course v6.7
"""Choose which production messages to send for human labelling (active learning).

    python capstone/tools/select_for_labeling.py --model artifacts/candidates/baseline/model.onnx \
        --pool replay_shifted --budget 200 --out results/label_queue.parquet

Uncertainty alone picks near-duplicates of the same confusing message, so the
budget is spread: rank by margin (top-1 minus top-2 probability), then take at
most `--per-intent` items per predicted intent and keep a random slice for an
unbiased estimate of production accuracy. Message text never leaves the
labelling queue; the evidence record holds counts and digests only.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

from mlopslab import INTENTS
from mlopslab.data import frame_digest, load_split
from mlopslab.evidence import record
from mlopslab.infer import OnnxIntentModel
from mlopslab.metrics import softmax


def select(probs: np.ndarray, budget: int, per_intent: int, random_share: float,
           seed: int = 0) -> tuple[np.ndarray, int]:
    """Return (indices, n_uncertain); the uncertain picks come first, the rest is a random slice."""
    top2 = np.sort(probs, axis=1)[:, -2:]
    margin = top2[:, 1] - top2[:, 0]                       # small margin = the model is torn
    pred = probs.argmax(1)
    n_random = int(budget * random_share)
    picked, per = [], {}
    for i in np.argsort(margin):                            # most uncertain first
        if len(picked) >= budget - n_random:
            break
        if per.get(pred[i], 0) < per_intent:                # diversity: cap per predicted intent
            picked.append(i)
            per[pred[i]] = per.get(pred[i], 0) + 1
    n_unc = len(picked)
    rest = np.setdiff1d(np.arange(len(probs)), picked)
    rng = np.random.default_rng(seed)                       # the per-intent cap may leave budget: fill it randomly
    picked += list(rng.choice(rest, size=min(budget - n_unc, len(rest)), replace=False))
    return np.asarray(picked), n_unc


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--pool", default="replay_shifted")
    ap.add_argument("--budget", type=int, default=200)
    ap.add_argument("--per-intent", type=int, default=25)
    ap.add_argument("--random-share", type=float, default=0.2)
    ap.add_argument("--out", default="results/label_queue.parquet")
    a = ap.parse_args()
    pool = load_split(a.pool)
    model = OnnxIntentModel(a.model)
    probs = softmax(np.concatenate([model.logits(pool.text.iloc[i:i + 512].tolist())
                                    for i in range(0, len(pool), 512)]))
    idx, n_unc = select(probs, a.budget, a.per_intent, a.random_share)
    queue = pool.iloc[idx][["message_id", "text", "lang", "channel"]].copy()
    queue["predicted"] = [INTENTS[k] for k in probs[idx].argmax(1)]
    queue["reason"] = ["uncertain"] * n_unc + ["random"] * (len(idx) - n_unc)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    queue.to_parquet(a.out, index=False)
    # How much better is uncertainty sampling at finding errors? (labels exist in the fixture)
    wrong = (probs.argmax(1) != pool.intent.map(INTENTS.index).to_numpy())
    rate_sel = float(wrong[idx[queue.reason.eq("uncertain").to_numpy()]].mean())
    rate_rand = float(wrong[idx[queue.reason.eq("random").to_numpy()]].mean())
    print(f"{len(queue)} queued ({queue.reason.value_counts().to_dict()}); error rate in uncertain picks "
          f"{rate_sel:.2f} vs random {rate_rand:.2f} vs pool {wrong.mean():.2f}")
    record("capstone", "label_queue", {"pool": a.pool, "pool_digest": frame_digest(pool), "model_digest": model.digest,
                                       "budget": a.budget, "per_intent_cap": a.per_intent,
                                       "by_lang": queue.lang.value_counts().to_dict(),
                                       "error_rate_uncertain": rate_sel, "error_rate_random": rate_rand,
                                       "error_rate_pool": float(wrong.mean())})


if __name__ == "__main__":
    main()
