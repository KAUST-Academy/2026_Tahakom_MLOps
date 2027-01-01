# Tahakom MLOps course v6.6
"""Nearest-rank quantiles for raw latency samples. Histogram estimates stay separate."""
from math import ceil
from fractions import Fraction


def nearest_rank(samples, probability):
    if not 0 < probability <= 1:
        raise ValueError("Probability must be in (0, 1]")
    values = sorted(x for x in samples if x is not None)
    if not values:
        return None
    return values[ceil(Fraction(str(probability)) * len(values)) - 1]
