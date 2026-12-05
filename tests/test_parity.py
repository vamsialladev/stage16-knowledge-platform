"""Postgres and the in-memory backend must rank the same chunks the same way (ADR 0002), and search over Postgres
must return nothing the independent oracle calls a leak or stale. CI's Postgres service only; the vectors come from
the test-only hashing embedder (parity is about the search code, not the model)."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from eval import oracle
from kplatform import catalog, ranking
from kplatform.access import Principal
from kplatform.config import SearchConfig
from kplatform.memory import MemoryIndex
from kplatform.pipeline import ingest
from kplatform.search import MODES, Searcher
from kplatform.store import vector_literal
from tests.fakes import HashEmbedder, OverlapReranker

ROOT = Path(__file__).resolve().parent.parent
TODAY = date(2026, 12, 4)
DEV = [json.loads(line) for line in (ROOT / "eval" / "queries_dev.jsonl").read_text(encoding="utf-8").splitlines()]
CATALOG = oracle.load()
CURRENT = oracle.current_ids(CATALOG)
CFG = SearchConfig()


def who_of(query: dict) -> Principal:
    p = query["principal"]
    return Principal(p["tenant"], p["property"], p["role"])


def load_hotel_documents(store: Any) -> HashEmbedder:
    tenants = catalog.load_tenants()
    for entry in catalog.load_entries():
        if entry["source"] == "public":
            continue
        meta, _ = catalog.validate(entry, tenants)
        path = catalog.source_file(meta) if meta else ROOT / "data" / str(entry.get("path", ""))
        store.apply(ingest(entry, path.read_bytes(), path.suffix, store, tenants), TODAY)
    embedder = HashEmbedder(dim=384)
    assert store.embed_pending(embedder, batch=16) == store.count("chunks")
    assert store.embed_pending(embedder) == 0
    return embedder


def rounded(pairs: list[tuple[int, float]], places: int) -> list[tuple[float, int]]:
    """Scores rounded, then ordered by (score, id): float noise between SQL and Python cannot reorder a list."""
    return sorted((-round(score, places), cid) for cid, score in pairs)


@pytest.fixture
def loaded(store: Any) -> tuple[Any, MemoryIndex, HashEmbedder]:
    embedder = load_hotel_documents(store)
    chunks, vectors, documents = store.export()
    return store, MemoryIndex(chunks, vectors, documents), embedder


def test_keyword_and_vector_legs_agree_on_every_dev_query(loaded: tuple[Any, MemoryIndex, HashEmbedder]) -> None:
    store, memory, embedder = loaded
    compared = 0
    for query in DEV:
        who = who_of(query)
        terms = ranking.query_terms(query["query"])
        pg_kw = store.keyword(terms, who, depth=CFG.bm25_depth, k1=CFG.bm25_k1, b=CFG.bm25_b)
        mem_kw = memory.keyword(terms, who, depth=CFG.bm25_depth, k1=CFG.bm25_k1, b=CFG.bm25_b)
        assert rounded(pg_kw, 9) == rounded(mem_kw, 9), query["id"]
        vector = embedder.embed_query(query["query"])
        pg_vec = store.vector(vector, who, depth=CFG.vector_depth)
        mem_vec = memory.vector(vector, who, depth=CFG.vector_depth)
        assert rounded(pg_vec, 5) == rounded(mem_vec, 5), query["id"]
        compared += len(pg_kw) + len(pg_vec)
    assert compared > 0


@pytest.mark.parametrize("mode", sorted(MODES))
def test_search_over_postgres_returns_no_leak_and_no_stale_chunk(
    loaded: tuple[Any, MemoryIndex, HashEmbedder], mode: str
) -> None:
    store, _, embedder = loaded
    engine = Searcher(store, embedder, OverlapReranker(), CFG)
    returned = 0
    for query in DEV:
        who = who_of(query)
        result = engine.search(query["query"], who, mode=mode)
        assert result.removed_by_post_check == 0, query["id"]
        principal = oracle.Principal(who.tenant, who.property, who.role)
        for doc_id in result.doc_ids:
            assert not oracle.is_leak(doc_id, principal, CATALOG), (query["id"], doc_id)
            assert doc_id in CURRENT, (query["id"], doc_id)
        returned += len(result.hits)
    assert returned > 0


def test_each_access_condition_holds_inside_the_sql(loaded: tuple[Any, MemoryIndex, HashEmbedder]) -> None:
    store, _, embedder = loaded
    cases = [
        # (principal, a document it must never get, a query that finds that document for a permitted reader)
        (Principal("tenant-b", "lakeview-inn", "hr"), "a-hr-incident-log", "incident log"),  # tenant
        (Principal("tenant-a", "mountain-lodge", "manager"), "a-br-budget-2027", "budget 2027"),  # property
        (Principal("tenant-a", "beach-resort", "guest"), "a-br-budget-2027", "budget 2027"),  # role
        (Principal("tenant-a", "beach-resort", "staff"), "a-br-policies-2024", "late checkout"),  # superseded
    ]
    for who, closed, query in cases:
        for pairs in (
            store.keyword(["incident", "log", "budget", "2027", "late", "checkout"], who, depth=500, k1=1.2, b=0.75),
            store.vector(embedder.embed_query(query), who, depth=500),
        ):
            got = {row.doc_id for row in store.rows([cid for cid, _ in pairs]).values()}
            assert closed not in got, (who, closed)


def test_rows_access_and_vector_literal(loaded: tuple[Any, MemoryIndex, HashEmbedder]) -> None:
    store, memory, _ = loaded
    some = [c.row.chunk_id for c in memory.chunks[:3]]
    assert store.rows(some) == memory.rows(some)
    assert store.rows([]) == {} and store.access([]) == {}
    assert store.access(["a-br-policies-2024"])["a-br-policies-2024"].is_current is False
    assert vector_literal([0.5, 1, -2.25]) == "[0.5,1,-2.25]"


def test_the_keyword_plan_is_explained_without_document_text(loaded: tuple[Any, MemoryIndex, HashEmbedder]) -> None:
    store, memory, _ = loaded
    who = Principal("tenant-a", "beach-resort", "guest")
    plan = store.explain_keyword(["pool", "hour"], who, depth=50, k1=1.2, b=0.75)
    assert "chunk_terms" in plan and "Execution Time" in plan
    assert not any(c.row.text[:40] in plan for c in memory.chunks if len(c.row.text) >= 40)


def test_vacuum_analyze_runs_outside_a_transaction_and_leaves_the_store_usable(
    loaded: tuple[Any, MemoryIndex, HashEmbedder],
) -> None:
    store, _, _ = loaded
    store.vacuum_analyze()
    with store.conn.cursor() as cur:
        cur.execute(
            "SELECT last_vacuum IS NOT NULL, last_analyze IS NOT NULL FROM pg_stat_user_tables WHERE relname = 'chunks'"
        )
        assert cur.fetchone() == (True, True)
    store.conn.commit()
    assert store.conn.autocommit is False
    assert store.keyword(["pool"], Principal("tenant-a", "beach-resort", "staff"), depth=5, k1=1.2, b=0.75)


def test_the_keyword_query_is_planned_per_call_never_server_prepared(
    loaded: tuple[Any, MemoryIndex, HashEmbedder],
) -> None:
    """psycopg prepares a statement after five runs; Postgres may then use a generic plan for every principal."""
    store, _, _ = loaded
    who = Principal("tenant-a", "beach-resort", "staff")
    for _ in range(8):
        store.keyword(["pool", "hour"], who, depth=50, k1=1.2, b=0.75)
    with store.conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM pg_prepared_statements WHERE statement LIKE '%permitted%'")
        prepared = cur.fetchone()[0]
    store.conn.commit()
    assert prepared == 0
