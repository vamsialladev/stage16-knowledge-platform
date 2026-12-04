from __future__ import annotations

import math
from collections import Counter

import pytest

from kplatform import ranking


def test_query_terms_are_unique_and_normalised() -> None:
    assert ranking.query_terms("Pool pool POOLS check-out") == ["pool", "check", "out", "checkout"]


def test_idf_is_the_lucene_form() -> None:
    assert ranking.idf(10, 1) == pytest.approx(math.log(1 + 9.5 / 1.5))
    assert ranking.idf(10, 10) > 0  # never negative, even for a term in every chunk


def test_bm25_matches_a_hand_computed_score() -> None:
    docs = [(1, 4, Counter({"pool": 2, "towel": 1})), (2, 2, Counter({"towel": 1})), (3, 6, Counter({"spa": 1}))]
    k1, b = 1.2, 0.75
    avgdl = 4.0
    idf_pool = math.log(1 + (3 - 1 + 0.5) / (1 + 0.5))
    idf_towel = math.log(1 + (3 - 2 + 0.5) / (2 + 0.5))
    expected_1 = idf_pool * 2 * (k1 + 1) / (2 + k1 * (1 - b + b * 4 / avgdl)) + idf_towel * 1 * (k1 + 1) / (
        1 + k1 * (1 - b + b * 4 / avgdl)
    )
    expected_2 = idf_towel * 1 * (k1 + 1) / (1 + k1 * (1 - b + b * 2 / avgdl))
    scored = ranking.bm25(["pool", "towel"], docs, k1=k1, b=b, depth=10)
    assert [cid for cid, _ in scored] == [1, 2]  # chunk 3 holds neither term
    assert scored[0][1] == pytest.approx(expected_1)
    assert scored[1][1] == pytest.approx(expected_2)


def test_bm25_depth_empty_terms_and_ties() -> None:
    docs = [(5, 3, Counter({"spa": 1})), (2, 3, Counter({"spa": 1})), (9, 3, Counter({"spa": 1}))]
    assert [cid for cid, _ in ranking.bm25(["spa"], docs, k1=1.2, b=0.75, depth=2)] == [2, 5]
    assert ranking.bm25([], docs, k1=1.2, b=0.75, depth=2) == []
    assert ranking.bm25(["spa"], [], k1=1.2, b=0.75, depth=2) == []


def test_rrf_adds_reciprocal_ranks() -> None:
    fused = dict(ranking.rrf([[1, 2, 3], [3, 1]], k=60))
    assert fused[1] == pytest.approx(1 / 61 + 1 / 62)
    assert fused[3] == pytest.approx(1 / 63 + 1 / 61)
    assert fused[2] == pytest.approx(1 / 62)
    assert [cid for cid, _ in ranking.rrf([[1, 2, 3], [3, 1]], k=60)] == [1, 3, 2]
    assert [cid for cid, _ in ranking.rrf([[7], [4]], k=60)] == [4, 7]  # a tie goes to the lower id
    with pytest.raises(ValueError):
        ranking.rrf([[1]], k=0)


def test_normalise_and_best_first() -> None:
    assert ranking.normalise([3.0, 4.0]) == pytest.approx([0.6, 0.8])
    assert ranking.normalise([0.0, 0.0]) == [0.0, 0.0]
    assert ranking.best_first([(3, 0.5), (1, 0.9), (2, 0.5)], 2) == [(1, 0.9), (2, 0.5)]
