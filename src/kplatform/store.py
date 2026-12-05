"""The Postgres store: documents, chunks, keyword statistics, quarantine, tombstones and lineage (ADR 0002).

Every write is one transaction:

* ``apply`` stores an ingest result. An indexed document's chunks are written, then the family's current version
  is recomputed in the same transaction, so there is no moment when two versions, or none, are served (ADR 0006).
  A quarantined result writes only its reason codes; an earlier good version of the same id stays served.
* ``forget`` removes a document and everything derived from it, leaves a tombstone, and recomputes the family
  (ADR 0008). Caches and the Explorer snapshot are cleared by the retrieval layer (M2).

"Current" means: the newest effective date in the family that is not in the future. ``refresh_all`` is run by the
folder watcher on every poll, so a version dated tomorrow becomes current within one poll interval of midnight.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import urlparse

from kplatform import access, lineage, text
from kplatform.access import DocAccess, Principal
from kplatform.pipeline import INDEXED, IngestResult
from kplatform.search import ChunkRow

if TYPE_CHECKING:
    from kplatform.memory import MemoryChunk
    from kplatform.models import Embedder

SCHEMA = Path(__file__).resolve().parents[2] / "db" / "schema.sql"
QUARANTINE_DAYS = 30
LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1", ""})


# BM25 over the chunks this principal may read (ADR 0014). N, df and the average length come from the permitted
# set, as in ``ranking.bm25``; the parity test holds the two together.
KEYWORD_SQL = f"""
WITH permitted AS MATERIALIZED (
    SELECT c.chunk_id, c.length FROM chunks c WHERE {access.PREDICATE}
), stats AS (
    SELECT count(*)::float8 AS n, GREATEST(avg(length)::float8, 1.0) AS avgdl FROM permitted
), df AS (
    SELECT t.term, count(*)::float8 AS df
    FROM chunk_terms t JOIN permitted p ON p.chunk_id = t.chunk_id
    WHERE t.term = ANY(%(terms)s::text[])
    GROUP BY t.term
)
SELECT t.chunk_id,
       sum(ln(1.0 + (s.n - d.df + 0.5) / (d.df + 0.5)) * t.tf * (%(k1)s + 1)
           / (t.tf + %(k1)s * (1 - %(b)s + %(b)s * p.length / s.avgdl))) AS score
FROM chunk_terms t
JOIN permitted p ON p.chunk_id = t.chunk_id
JOIN df d ON d.term = t.term
CROSS JOIN stats s
WHERE t.term = ANY(%(terms)s::text[])
GROUP BY t.chunk_id
ORDER BY score DESC, t.chunk_id
LIMIT %(depth)s
"""  # noqa: S608 - the f-string inserts a constant predicate; every value is a bound parameter

# Cosine similarity over the permitted chunks. HNSW with pgvector's iterative scan keeps a selective filter from
# returning fewer than ``depth`` rows (ADR 0004 trade-off).
VECTOR_SQL = f"""
SELECT c.chunk_id, 1 - (c.embedding <=> %(q)s::vector) AS score
FROM chunks c
WHERE {access.PREDICATE} AND c.embedding IS NOT NULL
ORDER BY c.embedding <=> %(q)s::vector, c.chunk_id
LIMIT %(depth)s
"""  # noqa: S608 - as above


def is_local_dsn(dsn: str) -> bool:
    return (urlparse(dsn).hostname or "") in LOCAL_HOSTS


def vector_literal(vector: Any) -> str:
    return "[" + ",".join(f"{float(x):.8g}" for x in vector) + "]"


class PgStore:
    def __init__(self, dsn: str) -> None:
        import psycopg

        self.conn = psycopg.connect(dsn, autocommit=False)

    def close(self) -> None:
        self.conn.close()

    def vacuum_analyze(self) -> None:
        """``VACUUM ANALYZE`` the whole database (it cannot run inside a transaction). Used before latency is timed,
        so a bulk write just before does not leave autovacuum running during the measurement (amendment A53)."""
        self.conn.commit()
        self.conn.autocommit = True
        try:
            self.conn.execute("VACUUM ANALYZE")
        finally:
            self.conn.autocommit = False

    @contextmanager
    def transaction(self) -> Iterator[Any]:
        with self.conn.transaction(), self.conn.cursor() as cur:
            yield cur

    def init_schema(self) -> None:
        with self.transaction() as cur:
            cur.execute(SCHEMA.read_text(encoding="utf-8"))

    def reset(self) -> None:
        """Empty every table (tests and a full re-index only)."""
        with self.transaction() as cur:
            cur.execute("TRUNCATE documents, chunks, chunk_terms, quarantine, tombstones, lineage_events CASCADE")

    # ----- quality.IndexView -----

    def _one(self, sql: str, params: tuple) -> Any:
        with self.conn.cursor() as cur:
            cur.execute(sql, params)
            row = cur.fetchone()
        self.conn.commit()
        return row

    def id_for_hash(self, content_hash: str) -> str | None:
        row = self._one("SELECT doc_id FROM documents WHERE content_hash = %s", (content_hash,))
        return row[0] if row else None

    def family_dates(self, family: str) -> dict[str, date]:
        with self.conn.cursor() as cur:
            cur.execute("SELECT doc_id, effective FROM documents WHERE family = %s", (family,))
            rows = cur.fetchall()
        self.conn.commit()
        return dict(rows)

    def is_tombstoned(self, content_hash: str) -> bool:
        return self._one("SELECT 1 FROM tombstones WHERE content_hash = %s", (content_hash,)) is not None

    # ----- writes -----

    def _events(self, cur: Any, doc_id: str, events: list[dict]) -> None:
        for event in events:
            cur.execute(
                "INSERT INTO lineage_events (run_id, event_type, job, doc_id, event_time, event)"
                " VALUES (%s, %s, %s, %s, %s, %s)",
                (
                    event["run"]["runId"],
                    event["eventType"],
                    event["job"]["name"],
                    doc_id,
                    event["eventTime"],
                    json.dumps(event),
                ),
            )

    def _refresh_family(self, cur: Any, family: str, today: date) -> None:
        cur.execute(
            "UPDATE documents SET is_current = (doc_id = ("
            "  SELECT doc_id FROM documents WHERE family = %(f)s AND effective <= %(t)s"
            "  ORDER BY effective DESC LIMIT 1)) IS TRUE"
            " WHERE family = %(f)s",
            {"f": family, "t": today},
        )
        cur.execute(
            "UPDATE chunks SET is_current = d.is_current FROM documents d"
            " WHERE chunks.doc_id = d.doc_id AND d.family = %s AND chunks.is_current IS DISTINCT FROM d.is_current",
            (family,),
        )

    def apply(self, result: IngestResult, today: date) -> None:
        with self.transaction() as cur:
            self._events(cur, result.doc_id, result.events)
            if result.status != INDEXED or result.meta is None:
                cur.execute(
                    "INSERT INTO quarantine (doc_id, content_hash, reasons, expires_at) VALUES (%s, %s, %s, %s)"
                    " ON CONFLICT (doc_id) DO UPDATE SET content_hash = EXCLUDED.content_hash,"
                    " reasons = EXCLUDED.reasons, quarantined_at = now(), expires_at = EXCLUDED.expires_at",
                    (result.doc_id, result.content_hash, result.reasons, today + timedelta(days=QUARANTINE_DAYS)),
                )
                return
            meta = result.meta
            cur.execute("DELETE FROM quarantine WHERE doc_id = %s", (meta.id,))
            cur.execute("DELETE FROM documents WHERE doc_id = %s", (meta.id,))
            cur.execute(
                "INSERT INTO documents (doc_id, version_id, tenant, properties, roles, classification, family,"
                " effective, source, trust, content_hash, chunker, redactions, warnings)"
                " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (
                    meta.id,
                    result.version_id,
                    meta.tenant,
                    list(meta.properties),
                    list(meta.roles),
                    meta.classification,
                    meta.family,
                    meta.effective,
                    meta.source,
                    meta.trust,
                    result.content_hash,
                    result.chunker,
                    json.dumps(result.redactions),
                    [w.code for w in result.warnings],
                ),
            )
            for chunk in result.chunks:
                cur.execute(
                    "INSERT INTO chunks (doc_id, version_id, ordinal, text, section, untrusted_instructions, tenant,"
                    " properties, roles, classification, length)"
                    " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING chunk_id",
                    (
                        meta.id,
                        result.version_id,
                        chunk.ordinal,
                        chunk.text,
                        list(chunk.section),
                        chunk.untrusted_instructions,
                        meta.tenant,
                        list(meta.properties),
                        list(meta.roles),
                        meta.classification,
                        len(text.terms(chunk.embed_text())),
                    ),
                )
                chunk_id = cur.fetchone()[0]
                counts = text.term_counts(chunk.embed_text())
                cur.executemany(
                    "INSERT INTO chunk_terms (chunk_id, term, tf) VALUES (%s, %s, %s)",
                    [(chunk_id, term, tf) for term, tf in counts.items()],
                )
            self._refresh_family(cur, meta.family, today)

    def refresh_all(self, today: date) -> None:
        with self.transaction() as cur:
            cur.execute("SELECT DISTINCT family FROM documents")
            for (family,) in cur.fetchall():
                self._refresh_family(cur, family, today)

    def forget(self, doc_id: str, reason: str, today: date) -> bool:
        """Remove a document and everything derived from it; leave a tombstone. False if the id is unknown."""
        with self.transaction() as cur:
            cur.execute("SELECT content_hash, family FROM documents WHERE doc_id = %s", (doc_id,))
            row = cur.fetchone()
            if row is None:
                return False
            content_hash, family = row
            events = lineage.forget_events(doc_id, content_hash, reason)
            cur.execute("DELETE FROM documents WHERE doc_id = %s", (doc_id,))  # chunks and terms cascade
            cur.execute("DELETE FROM quarantine WHERE doc_id = %s", (doc_id,))
            cur.execute(
                "INSERT INTO tombstones (content_hash, doc_id, reason) VALUES (%s, %s, %s)"
                " ON CONFLICT (content_hash) DO NOTHING",
                (content_hash, doc_id, reason),
            )
            self._events(cur, doc_id, events)
            self._refresh_family(cur, family, today)
            return True

    # ----- search.Backend -----

    def keyword(
        self,
        terms: list[str] | tuple[str, ...],
        who: Principal,
        *,
        depth: int,
        k1: float,
        b: float,
        prepare: bool | None = False,
    ) -> list[tuple[int, float]]:
        """BM25 over the permitted chunks. Planned on every call (``prepare=False``): psycopg's default prepares a
        statement after five runs, and Postgres may then reuse one generic plan made without the query's terms or
        principal (``prepare=None`` restores that, for the comparison in ``scripts/search_smoke.py``)."""
        if not terms:
            return []
        params = {**access.sql_params(who), "terms": list(terms), "k1": float(k1), "b": float(b), "depth": depth}
        with self.conn.cursor() as cur:
            cur.execute(KEYWORD_SQL, params, prepare=prepare)
            rows = cur.fetchall()
        self.conn.commit()
        return [(int(cid), float(score)) for cid, score in rows]

    def explain_keyword(
        self, terms: list[str] | tuple[str, ...], who: Principal, *, depth: int, k1: float, b: float
    ) -> str:
        """The executed plan of the keyword leg (EXPLAIN ANALYZE), for latency diagnosis in CI on the public dev
        queries. A plan shows the query's stemmed terms, so it is never called on live traffic (S7)."""
        params = {**access.sql_params(who), "terms": list(terms), "k1": float(k1), "b": float(b), "depth": depth}
        with self.conn.cursor() as cur:
            cur.execute("EXPLAIN (ANALYZE, BUFFERS) " + KEYWORD_SQL, params)
            plan = "\n".join(str(row[0]) for row in cur.fetchall())
        self.conn.commit()
        return plan

    def vector(self, query_vector: Any, who: Principal, *, depth: int) -> list[tuple[int, float]]:
        params = {**access.sql_params(who), "q": vector_literal(query_vector), "depth": depth}
        with self.transaction() as cur:
            cur.execute("SET LOCAL hnsw.ef_search = 100")
            cur.execute("SET LOCAL hnsw.iterative_scan = strict_order")
            cur.execute(VECTOR_SQL, params)
            rows = cur.fetchall()
        return [(int(cid), float(score)) for cid, score in rows]

    def rows(self, chunk_ids: Any) -> dict[int, ChunkRow]:
        ids = [int(cid) for cid in chunk_ids]
        if not ids:
            return {}
        with self.conn.cursor() as cur:
            cur.execute(
                "SELECT chunk_id, doc_id, version_id, ordinal, text, section, untrusted_instructions"
                " FROM chunks WHERE chunk_id = ANY(%s)",
                (ids,),
            )
            found = cur.fetchall()
        self.conn.commit()
        return {
            int(row[0]): ChunkRow(int(row[0]), row[1], row[2], int(row[3]), row[4], tuple(row[5]), bool(row[6]))
            for row in found
        }

    def access(self, doc_ids: Any) -> dict[str, DocAccess]:
        ids = list(doc_ids)
        if not ids:
            return {}
        with self.conn.cursor() as cur:
            cur.execute(
                "SELECT doc_id, tenant, properties, roles, classification, is_current FROM documents"
                " WHERE doc_id = ANY(%s)",
                (ids,),
            )
            found = cur.fetchall()
        self.conn.commit()
        return {row[0]: DocAccess(row[1], tuple(row[2]), tuple(row[3]), row[4], bool(row[5])) for row in found}

    # ----- reads for the API -----

    def citations(self, doc_ids: Any) -> dict[str, dict]:
        """What an app needs to cite a result: family, edition, effective date, source, classification, trust."""
        ids = list(doc_ids)
        if not ids:
            return {}
        with self.conn.cursor() as cur:
            cur.execute(
                "SELECT doc_id, family, version_id, effective, source, classification, trust FROM documents"
                " WHERE doc_id = ANY(%s)",
                (ids,),
            )
            found = cur.fetchall()
        self.conn.commit()
        return {
            r[0]: {
                "family": r[1],
                "version_id": r[2],
                "effective": r[3].isoformat(),
                "source": r[4],
                "classification": r[5],
                "trust": r[6],
            }
            for r in found
        }

    def status(self, doc_id: str) -> dict | None:
        """Indexed, quarantined or forgotten, with ids, dates, counts and reason codes only."""
        with self.conn.cursor() as cur:
            cur.execute(
                "SELECT d.version_id, d.tenant, d.family, d.effective, d.is_current, d.chunker, d.warnings,"
                " d.redactions, (SELECT count(*) FROM chunks c WHERE c.doc_id = d.doc_id),"
                " (SELECT count(*) FROM chunks c WHERE c.doc_id = d.doc_id AND c.embedding IS NULL)"
                " FROM documents d WHERE d.doc_id = %s",
                (doc_id,),
            )
            doc = cur.fetchone()
            cur.execute("SELECT reasons, quarantined_at, expires_at FROM quarantine WHERE doc_id = %s", (doc_id,))
            held = cur.fetchone()
            cur.execute("SELECT forgotten_at, reason FROM tombstones WHERE doc_id = %s", (doc_id,))
            gone = cur.fetchone()
        self.conn.commit()
        if doc is not None:
            return {
                "doc_id": doc_id,
                "state": "indexed",
                "version_id": doc[0],
                "tenant": doc[1],
                "family": doc[2],
                "effective": doc[3].isoformat(),
                "current": bool(doc[4]),
                "chunker": doc[5],
                "warnings": list(doc[6]),
                "redactions": doc[7],
                "chunks": int(doc[8]),
                "chunks_without_vector": int(doc[9]),
            }
        if held is not None:
            return {
                "doc_id": doc_id,
                "state": "quarantined",
                "reasons": list(held[0]),
                "quarantined_at": held[1].isoformat(),
                "expires_at": held[2].isoformat(),
            }
        if gone is not None:
            return {"doc_id": doc_id, "state": "forgotten", "forgotten_at": gone[0].isoformat(), "reason": gone[1]}
        return None

    def lineage(self, doc_id: str) -> list[dict]:
        with self.conn.cursor() as cur:
            cur.execute("SELECT event FROM lineage_events WHERE doc_id = %s ORDER BY event_id", (doc_id,))
            found = [row[0] for row in cur.fetchall()]
        self.conn.commit()
        return found

    def family_of(self, doc_id: str) -> list[str]:
        """Every stored version in the family of ``doc_id`` (empty if the id is unknown)."""
        with self.conn.cursor() as cur:
            cur.execute(
                "SELECT doc_id FROM documents WHERE family = (SELECT family FROM documents WHERE doc_id = %s)"
                " ORDER BY effective, doc_id",
                (doc_id,),
            )
            found = [row[0] for row in cur.fetchall()]
        self.conn.commit()
        return found

    # ----- embeddings -----

    def embed_pending(self, embedder: Embedder, batch: int = 128) -> int:
        """Embed every chunk that has no vector yet (all versions: a superseded one can become current again when
        a newer version is forgotten). Returns the number embedded."""
        done = 0
        while True:
            with self.conn.cursor() as cur:
                cur.execute(
                    "SELECT chunk_id, section, text FROM chunks WHERE embedding IS NULL ORDER BY chunk_id LIMIT %s",
                    (batch,),
                )
                pending = cur.fetchall()
            self.conn.commit()
            if not pending:
                return done
            rows = [ChunkRow(int(cid), "", "", 0, body, tuple(section), False) for cid, section, body in pending]
            vectors = embedder.embed_passages([row.embed_text() for row in rows])
            with self.transaction() as cur:
                cur.executemany(
                    "UPDATE chunks SET embedding = %s::vector WHERE chunk_id = %s",
                    [(vector_literal(v), row.chunk_id) for row, v in zip(rows, vectors, strict=True)],
                )
            done += len(rows)

    def export(self) -> tuple[list[MemoryChunk], dict[int, list[float]], dict[str, DocAccess]]:
        """Everything the in-memory backend needs: chunks with their access fields, vectors and documents."""
        from kplatform.memory import MemoryChunk

        with self.conn.cursor() as cur:
            cur.execute(
                "SELECT chunk_id, doc_id, version_id, ordinal, text, section, untrusted_instructions, tenant,"
                " properties, roles, classification, is_current, embedding::text FROM chunks ORDER BY chunk_id"
            )
            found = cur.fetchall()
            cur.execute("SELECT doc_id, tenant, properties, roles, classification, is_current FROM documents")
            docs = cur.fetchall()
        self.conn.commit()
        chunks = [
            MemoryChunk(
                ChunkRow(int(r[0]), r[1], r[2], int(r[3]), r[4], tuple(r[5]), bool(r[6])),
                r[7],
                tuple(r[8]),
                tuple(r[9]),
                r[10],
                bool(r[11]),
            )
            for r in found
        ]
        vectors = {int(r[0]): [float(x) for x in r[12].strip("[]").split(",")] for r in found if r[12]}
        documents = {d[0]: DocAccess(d[1], tuple(d[2]), tuple(d[3]), d[4], bool(d[5])) for d in docs}
        return chunks, vectors, documents

    # ----- reads used by tests and reports -----

    def current_by_family(self) -> dict[str, list[str]]:
        with self.conn.cursor() as cur:
            cur.execute("SELECT family, doc_id FROM documents WHERE is_current ORDER BY family, doc_id")
            rows = cur.fetchall()
        self.conn.commit()
        found: dict[str, list[str]] = {}
        for family, doc_id in rows:
            found.setdefault(family, []).append(doc_id)
        return found

    def count(self, table: str) -> int:
        if table not in {"documents", "chunks", "chunk_terms", "quarantine", "tombstones", "lineage_events"}:
            raise ValueError(table)
        row = self._one(f"SELECT count(*) FROM {table}", ())  # noqa: S608 - table name checked against a fixed set
        return int(row[0])

    def stale_chunks_marked_current(self) -> int:
        """Chunks flagged current whose document is not current. Must always be 0."""
        row = self._one(
            "SELECT count(*) FROM chunks c JOIN documents d USING (doc_id) WHERE c.is_current AND NOT d.is_current", ()
        )
        return int(row[0])
