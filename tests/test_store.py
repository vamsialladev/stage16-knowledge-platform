"""The Postgres store. Runs against the CI Postgres service (pgvector image); skipped where there is none."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date

import pytest

from kplatform import catalog, lineage, text
from kplatform.pipeline import ingest
from kplatform.store import PgStore, is_local_dsn

TENANTS = catalog.load_tenants()
ENTRIES = {raw["id"]: raw for raw in catalog.load_entries()}
TODAY = date(2026, 12, 4)


@pytest.fixture
def store(pg_dsn: str) -> Iterator[PgStore]:
    db = PgStore(pg_dsn)
    db.init_schema()
    db.reset()
    yield db
    db.reset()
    db.close()


def load(db: PgStore, doc_id: str, today: date = TODAY, **overrides: object):
    entry = dict(ENTRIES[doc_id], **overrides)
    meta, _ = catalog.validate(ENTRIES[doc_id], TENANTS)
    assert meta is not None
    path = catalog.source_file(meta)
    result = ingest(entry, path.read_bytes(), path.suffix, db, TENANTS)
    db.apply(result, today)
    return result


def test_local_dsn_check() -> None:
    assert is_local_dsn("postgresql://u:p@localhost:5432/kp")
    assert is_local_dsn("postgresql://u:p@127.0.0.1/kp")
    assert not is_local_dsn("postgresql://u:p@db.example.com/kp")


def test_an_indexed_document_is_stored_with_chunks_terms_and_lineage(store: PgStore) -> None:
    result = load(store, "a-br-policies-2026")
    assert store.count("documents") == 1
    assert store.count("chunks") == len(result.chunks)
    assert store.count("chunk_terms") == sum(len(text.term_counts(c.embed_text())) for c in result.chunks)
    assert store.count("lineage_events") == 2
    assert store.current_by_family() == {"a-br-policies": ["a-br-policies-2026"]}
    assert store.id_for_hash(result.content_hash) == "a-br-policies-2026"
    assert store.family_dates("a-br-policies") == {"a-br-policies-2026": date(2026, 3, 1)}


@pytest.mark.parametrize(
    "order", [("a-br-policies-2024", "a-br-policies-2026"), ("a-br-policies-2026", "a-br-policies-2024")]
)
def test_only_the_newest_version_is_current_whatever_the_ingest_order(store: PgStore, order: tuple[str, str]) -> None:
    for doc_id in order:
        load(store, doc_id)
    assert store.current_by_family() == {"a-br-policies": ["a-br-policies-2026"]}
    assert store.stale_chunks_marked_current() == 0
    with store.conn.cursor() as cur:
        cur.execute("SELECT DISTINCT is_current FROM chunks WHERE doc_id = 'a-br-policies-2024'")
        assert cur.fetchall() == [(False,)]
    store.conn.commit()


def test_a_future_dated_version_is_not_current_until_its_date(store: PgStore) -> None:
    load(store, "a-allergen-sop-v1")
    load(store, "a-allergen-sop-v2", today=date(2026, 8, 31))  # v2 takes effect 2026-09-01
    assert store.current_by_family() == {"a-allergen-sop": ["a-allergen-sop-v1"]}
    store.refresh_all(date(2026, 9, 1))
    assert store.current_by_family() == {"a-allergen-sop": ["a-allergen-sop-v2"]}
    assert store.stale_chunks_marked_current() == 0


def test_a_quarantined_document_leaves_reasons_only(store: PgStore) -> None:
    result = load(store, "a-br-fire-safety-scan")
    assert result.reasons == ["Q1_NO_TEXT"]
    assert store.count("documents") == 0 and store.count("chunks") == 0 and store.count("quarantine") == 1
    with store.conn.cursor() as cur:
        cur.execute("SELECT reasons FROM quarantine WHERE doc_id = 'a-br-fire-safety-scan'")
        assert cur.fetchone() == (["Q1_NO_TEXT"],)
    store.conn.commit()


def test_re_ingesting_the_same_id_replaces_its_chunks(store: PgStore) -> None:
    first = load(store, "a-br-spa-menu")
    load(store, "a-br-spa-menu")
    assert store.count("documents") == 1 and store.count("chunks") == len(first.chunks)


def test_forget_removes_everything_derived_and_leaves_a_tombstone(store: PgStore) -> None:
    load(store, "a-br-policies-2024")
    result = load(store, "a-br-policies-2026")
    assert store.forget("a-br-policies-2026", "data owner request", TODAY)
    with store.conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM chunks WHERE doc_id = 'a-br-policies-2026'")
        assert cur.fetchone() == (0,)
        cur.execute("SELECT doc_id, reason FROM tombstones")
        assert cur.fetchall() == [("a-br-policies-2026", "data owner request")]
        cur.execute("SELECT event FROM lineage_events WHERE job = 'forget'")
        events = [row[0] for row in cur.fetchall()]
    store.conn.commit()
    assert len(events) == 2
    for event in events:
        lineage.validate(event)
    assert store.is_tombstoned(result.content_hash)
    # The newest remaining version of the family becomes current again (newest effective date wins, ADR 0006).
    assert store.current_by_family() == {"a-br-policies": ["a-br-policies-2024"]}
    assert load(store, "a-br-policies-2026").reasons == ["Q7_TOMBSTONED"]


def test_forget_of_an_unknown_id(store: PgStore) -> None:
    assert store.forget("no-such-doc", "test", TODAY) is False
    assert store.count("tombstones") == 0


def test_count_refuses_unknown_tables(store: PgStore) -> None:
    with pytest.raises(ValueError):
        store.count("pg_user")
