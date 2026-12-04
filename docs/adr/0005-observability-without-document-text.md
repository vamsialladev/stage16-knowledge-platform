# 0005: Traces without document text; one dashboard

**Context.** Traces and logs are copied to more places, kept longer and read by more people than the index. Document
text or a guest's question on a span would undo redaction and deletion.

**Decision.**

- OpenTelemetry SDK. Spans: `ingest` (parse, quality, redact, chunk, embed, write, lineage) and `search` (auth,
  embed query, bm25, vector, fuse, rerank, post-check).
- Allowed attributes: ids, tenant, property, role, counts, durations, hashes, model names, cost. The query is recorded
  as a salted SHA-256 and its length. No document text, no query text, no PII.
- A test runs the dev queries and an ingest with an in-memory exporter and fails if any attribute value or log line
  contains a run of eight or more tokens from any document, or the raw text of any query.
- Exporters: in-memory in tests; OTLP to a local Jaeger in docker-compose; a JSON summary per CI run.
- Dashboard: the Explorer's "Platform health" page shows query latency (p50/p95), ingest latency, freshness lag and
  cost per 1,000 queries from the saved CI summaries, with the run id of each number.

**Trade-off.** Hashed queries make debugging a single bad answer harder; the trace id plus the app's own log (which
the app owns) is the way in.

**Result.** S7 = 0 in every CI run; planted bug: query text put on a span.
