"""Hybrid search with deny-by-default access (ADR 0004, ADR 0014).

    BM25 top 50 ─┐  (both legs see only chunks the principal may read, current versions only)
                 ├─ reciprocal rank fusion (k = 60) ─ cross-encoder on the top 30 ─ top 5 ─ post-check ─ results
    vector top 50┘

The backend (Postgres, or the in-memory twin used by the Explorer) applies the access rule inside each leg. The
post-check then re-reads each result's document and drops anything the principal may not read. That should never
happen; when it does, it is reported as a security incident (ids only, never text) and the chunk is not returned.

Modes for the ablations (pre-registration section 1): ``hybrid`` (the platform), ``no_rerank``, ``bm25``, ``vector``.
"""

from __future__ import annotations

import hashlib
import logging
import time
from collections import OrderedDict
from collections.abc import Callable, Iterator, Sequence
from contextlib import AbstractContextManager, contextmanager, nullcontext
from dataclasses import dataclass, field
from typing import Any, Protocol

from kplatform import access, ranking
from kplatform.access import DocAccess, Principal
from kplatform.config import SearchConfig
from kplatform.models import Embedder, Reranker

SECURITY_LOG = logging.getLogger("kplatform.security")
MAX_QUERY_CHARS = 1000
MODES = {
    # mode: (keyword leg, vector leg, rerank)
    "hybrid": (True, True, True),
    "no_rerank": (True, True, False),
    "bm25": (True, False, False),
    "vector": (False, True, False),
}


@dataclass(frozen=True)
class ChunkRow:
    chunk_id: int
    doc_id: str
    version_id: str
    ordinal: int
    text: str
    section: tuple[str, ...]
    untrusted_instructions: bool

    def embed_text(self) -> str:
        """Same as ``chunking.Chunk.embed_text``: what the models see."""
        return " > ".join(self.section) + "\n" + self.text if self.section else self.text


class Backend(Protocol):
    def keyword(
        self, terms: Sequence[str], who: Principal, *, depth: int, k1: float, b: float
    ) -> list[tuple[int, float]]: ...

    def vector(self, query_vector: Sequence[float], who: Principal, *, depth: int) -> list[tuple[int, float]]: ...

    def rows(self, chunk_ids: Sequence[int]) -> dict[int, ChunkRow]: ...

    def access(self, doc_ids: Sequence[str]) -> dict[str, DocAccess]: ...


@dataclass(frozen=True)
class Hit:
    rank: int
    chunk: ChunkRow
    fused_rank: int
    bm25_rank: int | None
    vector_rank: int | None
    rerank_score: float | None


@dataclass(frozen=True)
class Result:
    mode: str
    hits: list[Hit]
    removed_by_post_check: int = 0
    timings_ms: dict[str, float] = field(default_factory=dict)
    cached: bool = False

    @property
    def doc_ids(self) -> list[str]:
        return [hit.chunk.doc_id for hit in self.hits]


def query_hash(query: str) -> str:
    """What telemetry and logs carry instead of the query text (ADR 0005)."""
    return hashlib.sha256(query.encode("utf-8")).hexdigest()[:16]


def _log_incident(event: dict) -> None:
    SECURITY_LOG.error("post-check removed results: %s", event)


class Searcher:
    def __init__(
        self,
        backend: Backend,
        embedder: Embedder,
        reranker: Reranker | None,
        config: SearchConfig,
        *,
        cache_size: int = 256,
        cache_ttl_s: float = 60.0,
        clock: Callable[[], float] = time.monotonic,
        incident: Callable[[dict], None] = _log_incident,
        stage: Callable[[str], AbstractContextManager[Any]] = lambda name: nullcontext(),
    ) -> None:
        self.stage = stage
        self.backend = backend
        self.embedder = embedder
        self.reranker = reranker
        self.config = config
        self.cache_size = cache_size
        self.cache_ttl_s = cache_ttl_s
        self.clock = clock
        self.incident = incident
        self.cache: OrderedDict[tuple, tuple[float, Result]] = OrderedDict()

    def clear_caches(self) -> None:
        """Called after every ingest, version refresh and forget (ADR 0008)."""
        self.cache.clear()
        self.embedder.clear()

    def search(self, query: str, who: Principal, mode: str = "hybrid", k: int | None = None) -> Result:
        if mode not in MODES:
            raise ValueError(f"unknown mode {mode!r}")
        if len(query) > MAX_QUERY_CHARS:
            raise ValueError(f"queries are limited to {MAX_QUERY_CHARS} characters")
        k = k or self.config.k
        key = (query_hash(query), who, mode, k)
        held = self.cache.get(key)
        if held is not None and self.clock() - held[0] <= self.cache_ttl_s:
            self.cache.move_to_end(key)
            return Result(held[1].mode, held[1].hits, held[1].removed_by_post_check, held[1].timings_ms, cached=True)
        result = self._search(query, who, mode, k)
        self.cache[key] = (self.clock(), result)
        while len(self.cache) > self.cache_size:
            self.cache.popitem(last=False)
        return result

    @contextmanager
    def _timed(self, name: str, timings: dict[str, float]) -> Iterator[None]:
        mark = time.perf_counter()
        with self.stage(name):
            yield
        timings[name] = (time.perf_counter() - mark) * 1000

    def _search(self, query: str, who: Principal, mode: str, k: int) -> Result:
        use_keyword, use_vector, use_rerank = MODES[mode]
        cfg = self.config
        timings: dict[str, float] = {}
        started = time.perf_counter()

        keyword: list[int] = []
        terms = ranking.query_terms(query)
        if use_keyword and terms:
            with self._timed("keyword", timings):
                found = self.backend.keyword(terms, who, depth=cfg.bm25_depth, k1=cfg.bm25_k1, b=cfg.bm25_b)
                keyword = [cid for cid, _ in found]

        vector: list[int] = []
        if use_vector and query.strip():
            with self._timed("embed", timings):
                query_vector = self.embedder.embed_query(query)
            with self._timed("vector", timings):
                vector = [cid for cid, _ in self.backend.vector(query_vector, who, depth=cfg.vector_depth)]

        legs = [leg for leg, used in ((keyword, use_keyword), (vector, use_vector)) if used]
        with self._timed("fuse", timings):
            fused = [cid for cid, _ in ranking.rrf(legs, cfg.rrf_k)] if len(legs) > 1 else (legs[0] if legs else [])

        scores: dict[int, float] = {}
        if use_rerank and self.reranker is not None and fused:
            candidates = fused[: cfg.rerank_depth]
            with self._timed("rerank", timings):
                rows = self.backend.rows(candidates)
                texts = [rows[cid].embed_text() for cid in candidates]
                scores = dict(zip(candidates, self.reranker.score(query, texts), strict=True))
            fused_pos = {cid: pos for pos, cid in enumerate(fused)}
            # The reranked head, then the rest in fused order: a caller asking for more than rerank_depth results
            # still gets them (before, the tail was dropped; found in the rerank-depth sweep).
            order = sorted(candidates, key=lambda cid: (-scores[cid], fused_pos[cid])) + fused[len(candidates) :]
        else:
            order = list(fused)

        top = order[:k]
        with self._timed("post_check", timings):
            rows = self.backend.rows(top)
            kept_hits = self._post_check(top, rows, who)
        hits = [
            Hit(
                rank=rank,
                chunk=rows[cid],
                fused_rank=fused.index(cid) + 1,
                bm25_rank=keyword.index(cid) + 1 if cid in keyword else None,
                vector_rank=vector.index(cid) + 1 if cid in vector else None,
                rerank_score=scores.get(cid),
            )
            for rank, cid in enumerate(kept_hits, start=1)
        ]
        timings["total"] = (time.perf_counter() - started) * 1000
        return Result(mode, hits, len(top) - len(kept_hits), timings)

    def _post_check(self, top: list[int], rows: dict[int, ChunkRow], who: Principal) -> list[int]:
        present = [cid for cid in top if cid in rows]
        documents = self.backend.access(sorted({rows[cid].doc_id for cid in present}))
        kept, removed = access.split_allowed([rows[cid].doc_id for cid in present], documents, who)
        missing = [cid for cid in top if cid not in rows]
        if removed or missing:
            self.incident(
                {
                    "event": "post_check_removed",
                    "chunk_ids": [present[i] for i in removed] + missing,
                    "doc_ids": sorted({rows[present[i]].doc_id for i in removed}),
                    "tenant": who.tenant,
                    "property": who.property,
                    "role": who.role,
                }
            )
        return [present[i] for i in kept]
