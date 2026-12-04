"""An in-memory record of what is indexed: content hashes, family dates and tombstones.

Used by the ingest report, the tests and (later) the Explorer's in-memory backend. The Postgres store answers the
same three questions from its tables (``quality.IndexView``).
"""

from __future__ import annotations

from datetime import date

from kplatform.pipeline import INDEXED, IngestResult


class Registry:
    def __init__(self) -> None:
        self._hash_owner: dict[str, str] = {}
        self._families: dict[str, dict[str, date]] = {}
        self._tombstones: set[str] = set()

    def id_for_hash(self, content_hash: str) -> str | None:
        return self._hash_owner.get(content_hash)

    def family_dates(self, family: str) -> dict[str, date]:
        return dict(self._families.get(family, {}))

    def is_tombstoned(self, content_hash: str) -> bool:
        return content_hash in self._tombstones

    def record(self, result: IngestResult) -> None:
        if result.status != INDEXED or result.meta is None:
            return
        self._hash_owner[result.content_hash] = result.doc_id
        self._families.setdefault(result.meta.family, {})[result.doc_id] = result.meta.effective

    def apply(self, result: IngestResult, today: date) -> None:
        """The store interface used by the folder connector (no versions are served from a registry)."""
        self.record(result)

    def refresh_all(self, today: date) -> None:
        """Nothing to refresh: a registry serves nothing."""

    def forget(self, doc_id: str) -> None:
        for digest, owner in list(self._hash_owner.items()):
            if owner == doc_id:
                del self._hash_owner[digest]
                self._tombstones.add(digest)
        for members in self._families.values():
            members.pop(doc_id, None)
