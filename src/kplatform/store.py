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
from typing import Any
from urllib.parse import urlparse

from kplatform import lineage, text
from kplatform.pipeline import INDEXED, IngestResult

SCHEMA = Path(__file__).resolve().parents[2] / "db" / "schema.sql"
QUARANTINE_DAYS = 30
LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1", ""})


def is_local_dsn(dsn: str) -> bool:
    return (urlparse(dsn).hostname or "") in LOCAL_HOSTS


class PgStore:
    def __init__(self, dsn: str) -> None:
        import psycopg

        self.conn = psycopg.connect(dsn, autocommit=False)

    def close(self) -> None:
        self.conn.close()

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
