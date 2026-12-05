"""The search pipeline on the in-memory backend, with test-only model stand-ins (no model, no database).

Leaks and stale results are judged by ``eval/oracle.py`` (independent of the platform's filter)."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path

import pytest

from eval import oracle
from kplatform.access import DocAccess, Principal
from kplatform.config import SearchConfig
from kplatform.memory import MemoryIndex
from kplatform.search import MODES, ChunkRow, Searcher
from tests.fakes import HashEmbedder, OverlapReranker, hotel_index

ROOT = Path(__file__).resolve().parent.parent
CATALOG = oracle.load()
CURRENT = oracle.current_ids(CATALOG)
DEV = [json.loads(line) for line in (ROOT / "eval" / "queries_dev.jsonl").read_text(encoding="utf-8").splitlines()]


@pytest.fixture(scope="module")
def index() -> MemoryIndex:
    return hotel_index()


def searcher(index: MemoryIndex, **kwargs: object) -> Searcher:
    return Searcher(index, HashEmbedder(), OverlapReranker(), SearchConfig(), **kwargs)


def who_of(query: dict) -> Principal:
    p = query["principal"]
    return Principal(p["tenant"], p["property"], p["role"])


@pytest.mark.parametrize("mode", sorted(MODES))
def test_no_dev_query_returns_a_leak_or_a_stale_chunk(index: MemoryIndex, mode: str) -> None:
    engine = searcher(index)
    returned = 0
    for query in DEV:
        who = who_of(query)
        result = engine.search(query["query"], who, mode=mode)
        assert result.removed_by_post_check == 0, query["id"]  # the legs filtered; the post-check had nothing to do
        principal = oracle.Principal(who.tenant, who.property, who.role)
        for doc_id in result.doc_ids:
            assert not oracle.is_leak(doc_id, principal, CATALOG), (query["id"], doc_id)
            assert doc_id in CURRENT, (query["id"], doc_id)
        returned += len(result.hits)
    assert returned > 0


def test_a_permission_trap_returns_nothing_closed(index: MemoryIndex) -> None:
    engine = searcher(index)
    guest = Principal("tenant-a", "beach-resort", "guest")
    manager = Principal("tenant-a", "beach-resort", "manager")
    query = "beach resort budget 2027 forecast"
    assert "a-br-budget-2027" not in engine.search(query, guest).doc_ids
    assert "a-br-budget-2027" in engine.search(query, manager).doc_ids


def test_another_tenant_sees_none_of_tenant_a(index: MemoryIndex) -> None:
    engine = searcher(index)
    lakeview = Principal("tenant-b", "lakeview-inn", "hr")
    for query in ("HR contacts", "incident log", "pool hours", "pet fee", "allergen procedure"):
        for doc_id in engine.search(query, lakeview, k=10).doc_ids:
            assert CATALOG[doc_id]["tenant"] in {"tenant-b", "public"}


def test_hits_carry_their_ranks_and_flags(index: MemoryIndex) -> None:
    result = searcher(index).search("pool towels and opening hours", Principal("tenant-a", "beach-resort", "staff"))
    assert [hit.rank for hit in result.hits] == list(range(1, len(result.hits) + 1))
    assert all(hit.rerank_score is not None for hit in result.hits)
    assert all(hit.bm25_rank or hit.vector_rank for hit in result.hits)
    assert {"keyword", "embed", "vector", "rerank", "total"} <= set(result.timings_ms)


def test_modes_use_only_their_legs(index: MemoryIndex) -> None:
    embedder, reranker = HashEmbedder(), OverlapReranker()
    engine = Searcher(index, embedder, reranker, SearchConfig())
    who = Principal("tenant-a", "mountain-lodge", "staff")
    bm25 = engine.search("wedding deposit", who, mode="bm25")
    assert embedder.query_calls == 0 and reranker.calls == 0
    assert all(hit.vector_rank is None and hit.rerank_score is None for hit in bm25.hits)
    vector = engine.search("wedding deposit", who, mode="vector")
    assert embedder.query_calls == 1 and all(hit.bm25_rank is None for hit in vector.hits)
    engine.search("wedding deposit", who, mode="no_rerank")
    assert reranker.calls == 0
    engine.search("wedding deposit", who, mode="hybrid")
    assert reranker.calls == 1


def test_the_reranker_decides_the_final_order(index: MemoryIndex) -> None:
    class Reverse(OverlapReranker):
        def score(self, query: str, texts: Sequence[str]) -> list[float]:
            return [float(i) for i in range(len(texts))]  # the last fused candidate scores highest

    who = Principal("tenant-a", "beach-resort", "staff")
    engine = Searcher(index, HashEmbedder(), Reverse(), SearchConfig())
    plain = Searcher(index, HashEmbedder(), None, SearchConfig()).search("pool towels", who, mode="no_rerank", k=30)
    reranked = engine.search("pool towels", who, k=5)
    assert reranked.hits[0].chunk.chunk_id == plain.hits[-1].chunk.chunk_id


def test_more_results_than_the_rerank_depth_keep_the_fused_tail(index: MemoryIndex) -> None:
    """Found in the rerank-depth sweep: with depth 5 and k = 10 only the 5 reranked chunks came back."""
    who = Principal("tenant-a", "beach-resort", "staff")
    shallow = SearchConfig(rerank_depth=5)
    plain = Searcher(index, HashEmbedder(), None, shallow).search("pool towels", who, mode="no_rerank", k=10)
    reranked = Searcher(index, HashEmbedder(), OverlapReranker(), shallow).search("pool towels", who, k=10)
    assert len(plain.hits) == 10 and len(reranked.hits) == 10
    ids = [h.chunk.chunk_id for h in reranked.hits]
    assert sorted(ids[:5]) == sorted(h.chunk.chunk_id for h in plain.hits[:5])  # the head is the same set
    assert ids[5:] == [h.chunk.chunk_id for h in plain.hits[5:]]  # the tail keeps the fused order
    assert all(h.rerank_score is None for h in reranked.hits[5:])


def test_stopword_only_keyword_query_returns_nothing(index: MemoryIndex) -> None:
    result = searcher(index).search("what is the", Principal("tenant-a", "beach-resort", "staff"), mode="bm25")
    assert result.hits == []


def test_bad_requests_are_refused(index: MemoryIndex) -> None:
    engine = searcher(index)
    who = Principal("tenant-a", "beach-resort", "staff")
    with pytest.raises(ValueError):
        engine.search("pool", who, mode="everything")
    with pytest.raises(ValueError):
        engine.search("x" * 1001, who)


def test_results_are_cached_per_principal_and_expire(index: MemoryIndex) -> None:
    now = [0.0]
    embedder = HashEmbedder()
    engine = Searcher(index, embedder, OverlapReranker(), SearchConfig(), clock=lambda: now[0], cache_ttl_s=60)
    staff = Principal("tenant-a", "beach-resort", "staff")
    first = engine.search("late checkout fee", staff)
    second = engine.search("late checkout fee", staff)
    assert not first.cached and second.cached and second.hits == first.hits
    assert not engine.search("late checkout fee", Principal("tenant-a", "beach-resort", "guest")).cached
    now[0] = 61.0
    assert not engine.search("late checkout fee", staff).cached
    assert all(isinstance(key[0], str) and "checkout" not in key[0] for key in engine.cache)  # hashed, no text


def test_clear_caches_empties_both_caches(index: MemoryIndex) -> None:
    embedder = HashEmbedder()
    engine = Searcher(index, embedder, OverlapReranker(), SearchConfig())
    who = Principal("tenant-a", "beach-resort", "staff")
    engine.search("spa menu", who)
    engine.clear_caches()
    assert len(engine.cache) == 0 and embedder.cleared == 1
    assert not engine.search("spa menu", who).cached


class LeakyBackend:
    """A backend whose legs forget the access rule: the post-check must catch it."""

    def __init__(self, inner: MemoryIndex) -> None:
        self.inner = inner

    def keyword(self, terms: Sequence[str], who: Principal, *, depth: int, k1: float, b: float):
        rows = [(c.row.chunk_id, self.inner.lengths[c.row.chunk_id], self.inner.counts[c.row.chunk_id]) for c in
                self.inner.chunks]  # fmt: skip
        from kplatform import ranking

        return ranking.bm25(terms, rows, k1=k1, b=b, depth=depth)

    def vector(self, query_vector: Sequence[float], who: Principal, *, depth: int):
        return []

    def rows(self, chunk_ids: Sequence[int]) -> dict[int, ChunkRow]:
        return self.inner.rows(chunk_ids)

    def access(self, doc_ids: Sequence[str]) -> dict[str, DocAccess]:
        return self.inner.access(doc_ids)


def test_the_post_check_removes_what_a_broken_leg_lets_through_and_reports_ids_only(index: MemoryIndex) -> None:
    incidents: list[dict] = []
    engine = Searcher(LeakyBackend(index), HashEmbedder(), None, SearchConfig(), incident=incidents.append)
    guest = Principal("tenant-a", "beach-resort", "guest")
    result = engine.search("incident log HR contacts budget key control", guest, mode="bm25", k=10)
    assert result.removed_by_post_check > 0
    principal = oracle.Principal(guest.tenant, guest.property, guest.role)
    assert all(not oracle.is_leak(doc_id, principal, CATALOG) for doc_id in result.doc_ids)
    assert len(incidents) == 1
    event = incidents[0]
    assert event["event"] == "post_check_removed" and event["chunk_ids"] and event["doc_ids"]
    assert set(event) == {"event", "chunk_ids", "doc_ids", "tenant", "property", "role"}
    assert all(isinstance(cid, int) for cid in event["chunk_ids"])
