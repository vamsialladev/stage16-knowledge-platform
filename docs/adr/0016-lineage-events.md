# 0016: OpenLineage-style run events for ingest, re-index and deletion

**Context.** Compliance asks "where did this answer come from, and since when?"; a data owner asks "which apps were
served my old policy?". Lineage must not become another copy of the text.

**Decision.** Each ingest, re-index and deletion emits a run event shaped like OpenLineage (schema revision 2-0-2
field names): `eventType` (START, COMPLETE, FAIL), `eventTime`, `run.runId`, `job` (namespace `stage16`, name
`ingest` / `reindex` / `forget`), `inputs` (source URI or folder path, content SHA-256, licence), `outputs` (the
document version id, chunk count, embedding model) and `producer`. Stored in a `lineage_events` table and written
as JSON lines; validated against a checked-in JSON schema. Ids and hashes only, no text. Search results carry the
version id, so a served chunk can be traced to the ingest run that produced it.

**Trade-off.** "Style", not a certified integration: events are not sent to a lineage server (Marquez is Roadmap).

**Result.** A test follows one chunk from a search result back to its source hash and licence.
