"""The in-memory backend (ADR 0002): the same two search legs as Postgres, in Python and NumPy.

It serves the Explorer from a snapshot and is the second half of the parity test (``tests/test_parity.py``): the
same chunks and vectors must give the same BM25 ranking as the SQL and the same vector ranking as pgvector.

Each leg first keeps only the chunks the principal may read (the access rule on the chunk's copied fields), then
ranks; BM25 statistics come from that permitted set, as in SQL.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np

from kplatform import access, ranking, text
from kplatform.access import DocAccess, Principal
from kplatform.search import ChunkRow


@dataclass(frozen=True)
class MemoryChunk:
    row: ChunkRow
    tenant: str
    properties: tuple[str, ...]
    roles: tuple[str, ...]
    classification: str
    is_current: bool

    @property
    def access(self) -> DocAccess:
        return DocAccess(self.tenant, self.properties, self.roles, self.classification, self.is_current)


class MemoryIndex:
    def __init__(
        self,
        chunks: Sequence[MemoryChunk],
        vectors: Mapping[int, Sequence[float]],
        documents: Mapping[str, DocAccess],
    ) -> None:
        self.chunks = list(chunks)
        self.documents = dict(documents)
        self.by_id = {c.row.chunk_id: c for c in self.chunks}
        self.counts = {c.row.chunk_id: text.term_counts(c.row.embed_text()) for c in self.chunks}
        self.lengths = {cid: sum(counts.values()) for cid, counts in self.counts.items()}
        with_vectors = [c.row.chunk_id for c in self.chunks if c.row.chunk_id in vectors]
        self.vector_ids = np.array(with_vectors, dtype=np.int64)
        dim = len(next(iter(vectors.values()))) if vectors else 0
        matrix = np.array([vectors[cid] for cid in with_vectors], dtype=np.float32).reshape(len(with_vectors), dim)
        norms = np.linalg.norm(matrix, axis=1, keepdims=True)
        self.matrix = np.divide(matrix, norms, out=np.zeros_like(matrix), where=norms > 0)

    def _permitted(self, who: Principal) -> list[MemoryChunk]:
        return [c for c in self.chunks if access.allowed(c.access, who)]

    def keyword(
        self, terms: Sequence[str], who: Principal, *, depth: int, k1: float, b: float
    ) -> list[tuple[int, float]]:
        rows = [
            (c.row.chunk_id, self.lengths[c.row.chunk_id], self.counts[c.row.chunk_id]) for c in self._permitted(who)
        ]
        return ranking.bm25(terms, rows, k1=k1, b=b, depth=depth)

    def vector(self, query_vector: Sequence[float], who: Principal, *, depth: int) -> list[tuple[int, float]]:
        if not len(self.vector_ids):
            return []
        allowed_ids = {c.row.chunk_id for c in self._permitted(who)}
        mask = np.array([int(cid) in allowed_ids for cid in self.vector_ids], dtype=bool)
        if not mask.any():
            return []
        query = np.array(ranking.normalise(query_vector), dtype=np.float32)
        ids = self.vector_ids[mask]
        scores = self.matrix[mask] @ query
        order = np.lexsort((ids, -scores))[:depth]
        return [(int(ids[i]), float(scores[i])) for i in order]

    def rows(self, chunk_ids: Sequence[int]) -> dict[int, ChunkRow]:
        return {cid: self.by_id[cid].row for cid in chunk_ids if cid in self.by_id}

    def access(self, doc_ids: Sequence[str]) -> dict[str, DocAccess]:
        return {doc_id: self.documents[doc_id] for doc_id in doc_ids if doc_id in self.documents}

    def term_counts(self, chunk_id: int) -> Counter[str]:
        return self.counts[chunk_id]
