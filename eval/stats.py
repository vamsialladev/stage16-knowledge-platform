"""Confidence intervals for registration 001 (eval/preregistration.md section 5).

Percentile bootstrap over queries (10,000 resamples, seed 16 in marks.toml); the paired bootstrap for differences
resamples the same queries for both systems; a zero rate also gets its exact one-sided upper bound
(Clopper-Pearson). Standard library only, so the numbers do not depend on a numerical package's version.
"""

from __future__ import annotations

import math
import random
from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class Interval:
    estimate: float
    low: float
    high: float

    def as_dict(self, digits: int = 4) -> dict[str, float]:
        return {
            "estimate": round(self.estimate, digits),
            "low": round(self.low, digits),
            "high": round(self.high, digits),
        }


def mean(values: Sequence[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def percentile(sorted_values: Sequence[float], q: float) -> float:
    """Linear interpolation between closest ranks (the common "type 7" definition); ``q`` in [0, 1]."""
    if not sorted_values:
        raise ValueError("no values")
    position = (len(sorted_values) - 1) * q
    below = math.floor(position)
    above = math.ceil(position)
    if below == above:
        return float(sorted_values[below])
    weight = position - below
    return float(sorted_values[below] * (1 - weight) + sorted_values[above] * weight)


def _indices(n: int, resamples: int, seed: int) -> list[list[int]]:
    rng = random.Random(seed)  # noqa: S311 - reproducible resampling (registered seed), not security
    return [[rng.randrange(n) for _ in range(n)] for _ in range(resamples)]


def bootstrap(values: Sequence[float], *, resamples: int, seed: int, confidence: float = 0.95) -> Interval:
    """Percentile bootstrap CI of the mean of per-query values."""
    if not values:
        raise ValueError("no values")
    n = len(values)
    means = sorted(mean([values[i] for i in sample]) for sample in _indices(n, resamples, seed))
    tail = (1 - confidence) / 2
    return Interval(mean(values), percentile(means, tail), percentile(means, 1 - tail))


def paired_bootstrap(
    a: Sequence[float], b: Sequence[float], *, resamples: int, seed: int, confidence: float = 0.95
) -> Interval:
    """CI of mean(a) - mean(b), resampling the same query indices for both systems."""
    if len(a) != len(b) or not a:
        raise ValueError("paired values must be the same, non-zero length")
    n = len(a)
    diffs = sorted(
        mean([a[i] for i in sample]) - mean([b[i] for i in sample]) for sample in _indices(n, resamples, seed)
    )
    tail = (1 - confidence) / 2
    return Interval(mean(a) - mean(b), percentile(diffs, tail), percentile(diffs, 1 - tail))


def zero_rate_upper_bound(n: int, confidence: float = 0.95) -> float:
    """Exact one-sided upper bound on a rate after 0 events in ``n`` trials (Clopper-Pearson): 1 - alpha^(1/n)."""
    if n <= 0:
        raise ValueError("n must be positive")
    return 1 - (1 - confidence) ** (1 / n)
