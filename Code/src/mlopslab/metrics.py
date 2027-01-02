# Tahakom MLOps course v6.7
"""Metrics used in evaluation (Day 3), optimization gates (Day 6) and drift (Day 9)."""
from __future__ import annotations

import numpy as np
from sklearn.metrics import f1_score


def macro_f1(y_true, y_pred) -> float:
    return float(f1_score(y_true, y_pred, average="macro", zero_division=0))


def bootstrap_ci(y_true, y_pred, metric=macro_f1, n: int = 1000, alpha: float = 0.05, seed: int = 0):
    """Percentile bootstrap over items. Returns (point, low, high)."""
    y_true = np.asarray(y_true)
    y_pred = np.asarray(y_pred)
    rng = np.random.default_rng(seed)
    idx = np.arange(len(y_true))
    stats = []
    for _ in range(n):
        s = rng.choice(idx, size=len(idx), replace=True)
        stats.append(metric(y_true[s], y_pred[s]))
    lo, hi = np.quantile(stats, [alpha / 2, 1 - alpha / 2])
    return float(metric(y_true, y_pred)), float(lo), float(hi)


def paired_bootstrap_delta(y_true, pred_a, pred_b, metric=macro_f1, n: int = 1000, seed: int = 0):
    """CI for metric(b) - metric(a) on the same items (candidate minus baseline)."""
    y_true, pred_a, pred_b = map(np.asarray, (y_true, pred_a, pred_b))
    rng = np.random.default_rng(seed)
    idx = np.arange(len(y_true))
    deltas = []
    for _ in range(n):
        s = rng.choice(idx, size=len(idx), replace=True)
        deltas.append(metric(y_true[s], pred_b[s]) - metric(y_true[s], pred_a[s]))
    lo, hi = np.quantile(deltas, [0.025, 0.975])
    return float(metric(y_true, pred_b) - metric(y_true, pred_a)), float(lo), float(hi)


def softmax(logits: np.ndarray, temperature: float = 1.0) -> np.ndarray:
    z = logits / temperature
    z = z - z.max(axis=1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=1, keepdims=True)


def ece(probs: np.ndarray, y_true: np.ndarray, bins: int = 15) -> float:
    conf = probs.max(axis=1)
    pred = probs.argmax(axis=1)
    correct = (pred == y_true).astype(float)
    edges = np.linspace(0, 1, bins + 1)
    total = 0.0
    for lo, hi in zip(edges[:-1], edges[1:]):
        m = (conf > lo) & (conf <= hi)
        if m.any():
            total += m.mean() * abs(correct[m].mean() - conf[m].mean())
    return float(total)


def fit_temperature(logits: np.ndarray, y_true: np.ndarray) -> float:
    """Grid + refine search for the NLL-minimizing temperature (validation set only)."""
    def nll(t):
        p = softmax(logits, t)
        return -np.log(p[np.arange(len(y_true)), y_true] + 1e-12).mean()

    grid = np.linspace(0.25, 5.0, 96)
    best = grid[np.argmin([nll(t) for t in grid])]
    fine = np.linspace(max(0.05, best - 0.1), best + 0.1, 41)
    return float(fine[np.argmin([nll(t) for t in fine])])


def psi(expected: np.ndarray, actual: np.ndarray, eps: float = 1e-4) -> float:
    """Population stability index between two frequency vectors over the same bins."""
    e = np.asarray(expected, dtype=float)
    a = np.asarray(actual, dtype=float)
    e = e / e.sum()
    a = a / a.sum()
    e = np.clip(e, eps, None)
    a = np.clip(a, eps, None)
    return float(np.sum((a - e) * np.log(a / e)))


def js_distance(p: np.ndarray, q: np.ndarray) -> float:
    from scipy.spatial.distance import jensenshannon

    p = np.asarray(p, dtype=float)
    q = np.asarray(q, dtype=float)
    return float(jensenshannon(p / p.sum(), q / q.sum(), base=2))


def cohen_kappa(a, b) -> float:
    from sklearn.metrics import cohen_kappa_score

    return float(cohen_kappa_score(a, b))


def grouped_rate(outcomes: dict[str, list[bool]], n_boot: int = 10_000, seed: int = 7) -> dict:
    """A success rate whose uncertainty is computed over groups (e.g. policies), not items.

    Items in a group are correlated (three phrasings of one policy share one document), so
    the unit of resampling is the group. Returns the ratio estimate sum(k)/sum(n), a cluster
    bootstrap 95 % interval, the design effect against an independent-items analysis, the
    effective sample size n / max(deff, 1), and the per-group results.
    """
    import math
    import random

    groups = sorted((g, (sum(map(bool, v)), len(v))) for g, v in outcomes.items() if v)
    k, n, G = sum(x[1][0] for x in groups), sum(x[1][1] for x in groups), len(groups)
    p = k / n
    rng = random.Random(seed)
    boots = []
    for _ in range(n_boot):
        s = [groups[rng.randrange(G)][1] for _ in range(G)]
        boots.append(sum(a for a, _ in s) / sum(b for _, b in s))
    boots.sort()
    se_cluster = math.sqrt(G / (G - 1) * sum((kg - p * ng) ** 2 for _, (kg, ng) in groups)) / n if G > 1 else 0.0
    se_iid = math.sqrt(p * (1 - p) / n)
    deff = (se_cluster / se_iid) ** 2 if se_iid > 0 else 1.0
    return {"value": round(p, 3), "items": n, "groups": G,
            "ci95_group_bootstrap": [round(boots[int(0.025 * n_boot)], 3), round(boots[int(0.975 * n_boot) - 1], 3)],
            # effective n is capped at n: with few groups a design effect below 1 is noise, not extra information
            "design_effect": round(deff, 2), "effective_n": round(n / max(deff, 1.0), 1),
            "per_group": {g: f"{kg}/{ng}" for g, (kg, ng) in groups},
            "groups_all_failed": [g for g, (kg, _) in groups if kg == 0]}
