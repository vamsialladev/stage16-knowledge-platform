"""The platform's folder watcher embeds new chunks and clears the caches after every poll (found while planning the
freshness simulation: the store-only watcher did neither)."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from kplatform import catalog
from kplatform.registry import Registry
from kplatform.service import Platform
from tests.fakes import HashEmbedder
from tests.test_connectors import folder


class EmbeddingRegistry(Registry):
    def __init__(self) -> None:
        super().__init__()
        self.embed_calls = 0

    def embed_pending(self, embedder) -> int:
        self.embed_calls += 1
        return 0


class CountingSearcher:
    def __init__(self) -> None:
        self.clears = 0

    def clear_caches(self) -> None:
        self.clears += 1


def platform(store: EmbeddingRegistry, searcher: CountingSearcher) -> Platform:
    return Platform(store, searcher, HashEmbedder(), tenants=catalog.load_tenants(), today=lambda: date(2026, 12, 4))


def test_sync_embeds_only_when_something_was_indexed_and_always_clears_the_caches(tmp_path: Path) -> None:
    store, searcher = EmbeddingRegistry(), CountingSearcher()
    p, known, connector = platform(store, searcher), {}, folder(tmp_path)
    first = p.sync(connector, known)
    assert {r.doc_id for r in first} == {"t-policy", "t-no-roles"}
    assert (store.embed_calls, searcher.clears) == (1, 1)
    assert p.sync(connector, known) == []
    assert (store.embed_calls, searcher.clears) == (1, 2)  # nothing new, but a date may have flipped a version


def test_watch_syncs_on_every_poll(tmp_path: Path) -> None:
    store, searcher = EmbeddingRegistry(), CountingSearcher()
    sleeps: list[float] = []
    known = platform(store, searcher).watch(folder(tmp_path), interval=60, polls=3, sleep=sleeps.append)
    assert sleeps == [60, 60] and searcher.clears == 3 and store.embed_calls == 1
    assert set(known) == {"t-policy", "t-no-roles"}
