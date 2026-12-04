# 0008: Retention per classification; "forget this document" verified by a canary

**Context.** GDPR Article 17 (erasure) and Article 5(1)(c, e) (minimisation, storage limitation) apply to personal
data in documents. A deletion that clears the main table but leaves vectors, keyword statistics, caches, snapshots,
traces or logs is not a deletion.

**Decision.**

- **Retention:** current documents are kept while current. Superseded versions: 365 days for audit, then purged.
  Quarantined documents: 30 days. Query logs: 30 days, with query text hashed only. Lineage events: kept, but they
  hold ids and hashes only.
- **Forget:** `DELETE /v1/documents/{id}` (admin key, reason required) runs one routine that removes the document and
  all its versions from `documents`, `chunks`, `chunk_terms` (and the corpus statistics), the vector index, the query
  cache, the embedding cache and the Explorer snapshot manifest; writes a **tombstone** (id, hash of the content,
  time, reason; no text); and emits a lineage event. A re-ingest of the same content hash is refused unless the data
  owner lifts the tombstone.
- **Verification:** a test document carries a unique canary token. After forget, a check searches a database dump,
  the caches, the snapshot, the log files and the exported spans for the canary and its embedding neighbours (top-1
  similarity to the canary chunk's vector must come from another document). Zero hits is the mark; the test runs three
  times in CI.

**Trade-off.** Backups and CI artefacts made before the deletion still hold the document; the runbook names them and
their expiry (Actions artefacts: 30 days in this repository's settings).

**Result.** S6 = 0 in three runs; planted bug: the query cache is not cleared.
