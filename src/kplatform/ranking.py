"""Ranking maths shared by both backends: BM25 (ADR 0014) and reciprocal rank fusion.

BM25 uses the Lucene form of IDF, ``ln(1 + (N - df + 0.5) / (df + 0.5))``, with N, df and the average length
computed over the chunks **this principal may read** (so a closed document cannot shift scores). The Postgres store
computes the same formula in SQL; a parity test holds the two together.

Ties are broken by chunk id everywhere, so a ranking is deterministic.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Iterable, Sequence

from kplatform import text


def query_terms(query: str) -> list[str]:
    """Unique keyword terms of a query, in order. Repeated words do not count twice."""
    return list(dict.fromkeys(text.terms(query)))


def idf(n: int, df: int) -> float:
    return math.log(1.0 + (n - df + 0.5) / (df + 0.5))


def bm25(
    terms: Sequence[str],
    docs: Iterable[tuple[int, int, Counter[str]]],
    *,
    k1: float,
    b: float,
    depth: int,
) -> list[tuple[int, float]]:
    """Score ``(chunk_id, length, term counts)`` rows; return the best ``depth`` as ``(chunk_id, score)``."""
    rows = list(docs)
    if not terms or not rows:
        return []
    n = len(rows)
    avgdl = max(sum(length for _, length, _ in rows) / n, 1.0)
    wanted = set(terms)
    df: Counter[str] = Counter()
    for _, _, counts in rows:
        df.update(term for term in wanted if counts.get(term))
    scored: list[tuple[int, float]] = []
    for chunk_id, length, counts in rows:
        score = 0.0
        matched = False
        for term in terms:
            tf = counts.get(term, 0)
            if not tf:
                continue
            matched = True
            score += idf(n, df[term]) * tf * (k1 + 1) / (tf + k1 * (1 - b + b * length / avgdl))
        if matched:
            scored.append((chunk_id, score))
    scored.sort(key=lambda pair: (-pair[1], pair[0]))
    return scored[:depth]


def rrf(rankings: Sequence[Sequence[int]], k: int) -> list[tuple[int, float]]:
    """Reciprocal rank fusion: each list adds ``1 / (k + rank)`` (rank from 1) to every id it holds."""
    if k <= 0:
        raise ValueError("the fusion constant must be positive")
    scores: dict[int, float] = {}
    for ranking in rankings:
        for rank, chunk_id in enumerate(ranking, start=1):
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda pair: (-pair[1], pair[0]))


def normalise(vector: Sequence[float]) -> list[float]:
    """Unit length (cosine similarity is then a dot product). A zero vector stays zero."""
    norm = math.sqrt(sum(x * x for x in vector))
    return [x / norm for x in vector] if norm else [0.0 for _ in vector]


def best_first(scored: Iterable[tuple[int, float]], depth: int) -> list[tuple[int, float]]:
    return sorted(scored, key=lambda pair: (-pair[1], pair[0]))[:depth]
