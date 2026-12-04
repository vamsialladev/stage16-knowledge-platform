"""Ingestion connectors: the catalogue plus a folder of files, polled for changes (plan section 5).

The folder connector is the pattern for SharePoint or Drive connectors (Roadmap): it lists catalogue entries, reads
each document's stored file, and hands new or changed content (by SHA-256) to the pipeline. ``watch`` polls every
``interval`` seconds (60 by default, ADR 0006); after each poll the store recomputes current versions, so a
version whose effective date arrives becomes current within one interval.
"""

from __future__ import annotations

import hashlib
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Protocol

from kplatform import catalog, pii
from kplatform.pipeline import IngestResult, ingest
from kplatform.quality import IndexView


class Store(IndexView, Protocol):
    def apply(self, result: IngestResult, today: date) -> None: ...

    def refresh_all(self, today: date) -> None: ...


@dataclass(frozen=True)
class SourceFile:
    entry: dict
    path: Path
    digest: str


class FolderConnector:
    def __init__(self, catalog_path: Path = catalog.CATALOG, data_root: Path = catalog.ROOT / "data") -> None:
        self.catalog_path = catalog_path
        self.data_root = data_root

    def scan(self) -> list[SourceFile]:
        tenants = catalog.load_tenants()
        found: list[SourceFile] = []
        for entry in catalog.load_entries(self.catalog_path):
            meta, _ = catalog.validate(entry, tenants)
            if meta is not None:
                path = catalog.source_file(meta, self.data_root)
            else:  # still ingested, so the gate records why it is quarantined
                path = self.data_root / str(entry.get("path") or f"missing/{entry.get('id', 'unnamed')}")
            digest = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else ""
            found.append(SourceFile(entry, path, digest))
        return found

    def changed(self, known: dict[str, str]) -> list[SourceFile]:
        """Files whose content differs from the digest last ingested for their id (new ids included)."""
        return [item for item in self.scan() if item.digest and known.get(str(item.entry.get("id"))) != item.digest]


def poll_once(
    connector: FolderConnector,
    store: Store,
    known: dict[str, str],
    today: date,
    name_finder: pii.NameFinder | None = None,
    chunker: str = "structure",
) -> list[IngestResult]:
    tenants = catalog.load_tenants()
    results: list[IngestResult] = []
    for item in connector.changed(known):
        result = ingest(
            item.entry,
            item.path.read_bytes(),
            item.path.suffix,
            store,
            tenants,
            chunker=chunker,
            name_finder=name_finder,
            source_uri=item.path.name,
        )
        store.apply(result, today)
        known[result.doc_id] = item.digest
        results.append(result)
    store.refresh_all(today)
    return results


def watch(
    connector: FolderConnector,
    store: Store,
    interval: float = 60.0,
    polls: int | None = None,
    clock: Callable[[], date] = date.today,
    sleep: Callable[[float], None] = time.sleep,
    name_finder: pii.NameFinder | None = None,
) -> dict[str, str]:
    """Poll until ``polls`` polls have run (forever if None). Returns the digests last ingested, by id.

    Store only: no vectors and no cache to clear. A running platform watches through ``Platform.watch``, which
    also embeds new chunks and clears the search caches after each poll."""
    known: dict[str, str] = {}
    done = 0
    while polls is None or done < polls:
        poll_once(connector, store, known, clock(), name_finder)
        done += 1
        if polls is None or done < polls:
            sleep(interval)
    return known
