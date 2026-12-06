# Architecture decision records

Each record: context, decision, trade-off, result. "Result" is filled in when the decision has been tested; until
then it says what will show whether the decision was right. Records are never rewritten; a reversal is a new record.

| # | Decision | Status |
|---|---|---|
| [0001](0001-plan-and-baseline-first.md) | Plan, baseline and pre-registration merged before any pipeline code | Accepted |
| [0002](0002-postgres-pgvector-one-store.md) | Postgres + pgvector as the one store; BM25 computed in SQL; an in-memory twin for the Explorer, parity-tested | Accepted |
| [0003](0003-api-v1-and-tenant-keys.md) | API v1; tenant-bound app keys stored as hashes (from Stage 12) | Accepted |
| [0004](0004-deny-by-default-retrieval.md) | Deny-by-default access inside both search legs, a post-check, and an independent scoring oracle | Accepted |
| [0005](0005-observability-without-document-text.md) | OpenTelemetry traces with no document text; query text hashed; one dashboard | Accepted |
| [0006](0006-versions-and-freshness.md) | Version families; the current flag flips in one transaction; superseded versions never served | Accepted |
| [0007](0007-pii-redaction-at-ingest.md) | PII detected and redacted before chunking, embedding or logging | Accepted |
| [0008](0008-retention-and-deletion.md) | Retention per classification; "forget this document" verified by a canary | Accepted |
| [0009](0009-quality-gate-and-quarantine.md) | A quality gate on every ingest; failures quarantined, never half-indexed | Accepted |
| [0010](0010-sealed-heldout-private-store.md) | Held-out queries in a private store repository, scored once in its own CI | Accepted |
| [0011](0011-documents-are-data.md) | Documents are data: injection flagged at ingest, never followed | Accepted |
| [0012](0012-planted-bug-proofs.md) | Every guard has a planted bug that a test must catch | Accepted |
| [0013](0013-open-models-on-cpu.md) | bge-small embeddings and a MiniLM cross-encoder through FastEmbed (ONNX, CPU) | Accepted |
| [0014](0014-hybrid-retrieval-and-chunking.md) | Structure-aware chunks; BM25 + vector with reciprocal rank fusion; rerank the top 30 | Accepted |
| [0015](0015-explorer-and-answer-mode.md) | Explorer on a free host from a hash-checked snapshot; answer mode off by default, $0.25/day cap | Live search superseded by 0017; answer mode still off |
| [0016](0016-lineage-events.md) | OpenLineage-style run events for ingest, re-index and deletion | Accepted |
| [0017](0017-explorer-from-stored-results.md) | The Explorer shows stored results from real runs, each with its log row, run and file; no live search | Accepted |
