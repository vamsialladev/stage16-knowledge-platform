# 0009: A quality gate on every ingest; quarantine, never half-index

**Context.** Bad inputs are common: a scanned PDF with no text layer (Stage 1's fire-safety scan), broken encodings,
empty exports, a document without an owner or access rule, the same file twice.

**Decision.** Every ingest runs checks before anything is indexed. A failure moves the document to quarantine with a
reason code; nothing of it is searchable. Checks:

| Code | Check |
|---|---|
| `Q1_NO_TEXT` | fewer than 200 characters of text per page on average (a PDF without a text layer) |
| `Q2_ENCODING` | more than 1% replacement or control characters |
| `Q3_CATALOGUE` | missing or invalid catalogue field (tenant, properties, roles, classification, family, effective) |
| `Q4_PUBLIC_SCOPE` | tenant `public` on a document not classified public |
| `Q5_DUPLICATE` | same content hash already indexed under another id |
| `Q6_FAMILY_DATE` | another version of the family has the same effective date |
| `Q7_TOMBSTONED` | content hash matches a forgotten document |
| `Q8_SIZE` | over the size limit (default 20 MB) or zero chunks after chunking |

Warnings (indexed, reported): instruction-like text (ADR 0011), unusually high PII count, very short sections.

**Trade-off.** A strict gate blocks legitimate odd documents; the runbook "bad ingest" says how a data owner fixes and
resubmits, and quarantine keeps the evidence for 30 days.

**Result.** G2: every planted bad type quarantined, no registered good document rejected; planted bug per check.
