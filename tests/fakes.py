"""Test-only stand-ins for the two models, and a small in-memory index built from the synthetic hotel documents.

Never used for a reported number (owner's rule: mocks only in unit tests and CI plumbing). Every reported result
comes from the real models in CI.
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from datetime import date

from kplatform import catalog, ranking, text
from kplatform.access import DocAccess
from kplatform.memory import MemoryChunk, MemoryIndex
from kplatform.pipeline import INDEXED, ingest
from kplatform.registry import Registry
from kplatform.search import ChunkRow

TODAY = date(2026, 12, 4)


class HashEmbedder:
    """Bag of hashed keyword terms: similar wording gives similar vectors. Deterministic, no model."""

    name = "hash-test"

    def __init__(self, dim: int = 64) -> None:
        self.dim = dim
        self.query_calls = 0
        self.cleared = 0

    def _vector(self, source: str) -> list[float]:
        vector = [0.0] * self.dim
        for term in text.terms(source):
            vector[int(hashlib.sha256(term.encode()).hexdigest()[:8], 16) % self.dim] += 1.0
        return ranking.normalise(vector)

    def embed_passages(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._vector(t) for t in texts]

    def embed_query(self, source: str) -> list[float]:
        self.query_calls += 1
        return self._vector(source)

    def clear(self) -> None:
        self.cleared += 1


class OverlapReranker:
    """Scores a passage by how many distinct query terms it holds."""

    name = "overlap-test"

    def __init__(self) -> None:
        self.calls = 0

    def score(self, query: str, texts: Sequence[str]) -> list[float]:
        self.calls += 1
        wanted = set(text.terms(query))
        return [float(len(wanted & set(text.terms(t)))) for t in texts]


def hotel_index(
    embedder: HashEmbedder | None = None, today: date = TODAY, skip: frozenset[str] = frozenset()
) -> MemoryIndex:
    """Every synthetic hotel document through the real pipeline, into an in-memory index (no public documents:
    those are large and live in CI)."""
    embedder = embedder or HashEmbedder()
    tenants = catalog.load_tenants()
    registry = Registry()
    results = []
    for entry in catalog.load_entries():
        if entry["source"] == "public" or entry["id"] in skip:
            continue
        meta, _ = catalog.validate(entry, tenants)
        if meta is None:
            continue
        path = catalog.source_file(meta)
        result = ingest(entry, path.read_bytes(), path.suffix, registry, tenants)
        registry.record(result)
        if result.status == INDEXED and result.meta is not None:
            results.append(result)
    newest: dict[str, tuple[date, str]] = {}
    for result in results:
        meta = result.meta
        if meta.effective <= today and (meta.family not in newest or meta.effective > newest[meta.family][0]):
            newest[meta.family] = (meta.effective, meta.id)
    current = {doc_id for _, doc_id in newest.values()}
    chunks: list[MemoryChunk] = []
    documents: dict[str, DocAccess] = {}
    next_id = 1
    for result in results:
        meta = result.meta
        is_current = meta.id in current
        documents[meta.id] = DocAccess(meta.tenant, meta.properties, meta.roles, meta.classification, is_current)
        for chunk in result.chunks:
            row = ChunkRow(
                next_id, meta.id, result.version_id, chunk.ordinal, chunk.text, chunk.section,
                chunk.untrusted_instructions,
            )  # fmt: skip
            chunks.append(MemoryChunk(row, meta.tenant, meta.properties, meta.roles, meta.classification, is_current))
            next_id += 1
    vectors = dict(
        zip(
            [c.row.chunk_id for c in chunks],
            embedder.embed_passages([c.row.embed_text() for c in chunks]),
            strict=True,
        )
    )
    return MemoryIndex(chunks, vectors, documents)
