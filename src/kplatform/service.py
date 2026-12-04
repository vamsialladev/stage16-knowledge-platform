"""The platform service behind the API: search, ingest, forget, status, lineage.

Every write clears the search caches afterwards (ADR 0008), so no cached result can outlive the data it came from.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Any

from kplatform import catalog, connectors, pii
from kplatform.access import Principal
from kplatform.models import Embedder
from kplatform.pipeline import INDEXED, IngestResult, ingest
from kplatform.search import Result, Searcher

SCOPES = ("family", "version")


@dataclass(frozen=True)
class Forgotten:
    doc_ids: list[str]
    now_current: list[str]


class Platform:
    def __init__(
        self,
        store: Any,
        searcher: Searcher,
        embedder: Embedder,
        *,
        tenants: dict[str, frozenset[str]] | None = None,
        name_finder: pii.NameFinder | None = None,
        today: Callable[[], date] = date.today,
    ) -> None:
        self.store = store
        self.searcher = searcher
        self.embedder = embedder
        self.tenants = tenants if tenants is not None else catalog.load_tenants()
        self.name_finder = name_finder
        self.today = today

    def search(self, query: str, who: Principal, mode: str = "hybrid", k: int | None = None) -> Result:
        return self.searcher.search(query, who, mode=mode, k=k)

    def citations(self, doc_ids: list[str]) -> dict[str, dict]:
        return self.store.citations(doc_ids)

    def ingest(self, entry: dict, data: bytes, suffix: str, source_uri: str = "") -> tuple[IngestResult, int]:
        """Pipeline, one-transaction write, then vectors for the new chunks. Returns the result and how many chunks
        were embedded."""
        result = ingest(
            entry, data, suffix, self.store, self.tenants, name_finder=self.name_finder, source_uri=source_uri
        )
        self.store.apply(result, self.today())
        embedded = self.store.embed_pending(self.embedder) if result.status == INDEXED else 0
        self.searcher.clear_caches()
        return result, embedded

    def forget(self, doc_id: str, reason: str, scope: str = "family") -> Forgotten | None:
        """Forget one version, or (the default, ADR 0008) every stored version of its family. None if unknown."""
        if scope not in SCOPES:
            raise ValueError(f"scope must be one of {SCOPES}")
        if not reason.strip():
            raise ValueError("a reason is required")
        members = self.store.family_of(doc_id)
        if not members:
            return None
        targets = members if scope == "family" else [doc_id]
        forgotten = [target for target in targets if self.store.forget(target, reason, self.today())]
        self.searcher.clear_caches()
        survivors = [d for d in members if d not in forgotten]
        now_current = [d for d in survivors if (self.store.status(d) or {}).get("current")]
        return Forgotten(forgotten, now_current)

    def sync(self, connector: connectors.FolderConnector, known: dict[str, str]) -> list[IngestResult]:
        """One poll of a folder connector, as the watcher runs it: new or changed files through the pipeline,
        current versions recomputed, vectors for the new chunks, then the caches cleared. Without the last two a
        document dropped in the folder would be keyword-searchable only and a cached result could outlive it."""
        results = connectors.poll_once(connector, self.store, known, self.today(), self.name_finder)
        if any(r.status == INDEXED for r in results):
            self.store.embed_pending(self.embedder)
        self.searcher.clear_caches()
        return results

    def watch(
        self,
        connector: connectors.FolderConnector,
        interval: float = 60.0,
        polls: int | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> dict[str, str]:
        """``sync`` every ``interval`` seconds (ADR 0006) until ``polls`` polls have run (forever if None)."""
        known: dict[str, str] = {}
        done = 0
        while polls is None or done < polls:
            self.sync(connector, known)
            done += 1
            if polls is None or done < polls:
                sleep(interval)
        return known

    def refresh(self) -> None:
        """Recompute current versions (a version dated today becomes current) and clear the caches."""
        self.store.refresh_all(self.today())
        self.searcher.clear_caches()

    def status(self, doc_id: str) -> dict | None:
        return self.store.status(doc_id)

    def lineage(self, doc_id: str) -> list[dict]:
        return self.store.lineage(doc_id)
