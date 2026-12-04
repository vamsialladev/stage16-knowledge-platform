# Runbook: deletion request

**When:** a data owner asks to remove a document ("forget this document"), or a person asks for their personal data
to be erased (GDPR Article 17) and it may be inside documents.

## A. Forget a document

1. **Check the request.** Who asks (data owner of the document, or privacy lead), which document id, why. Record the
   request id. A deletion is not reversible from the platform.
2. **Run** `DELETE /v1/documents/{id}` with an admin key and the reason. The routine (ADR 0008) removes every version
   from the documents, chunks, keyword statistics, vectors, query cache, embedding cache and the Explorer snapshot
   manifest, writes a tombstone (id, content hash, time, reason; no text) and a lineage event.
   **Note:** forgetting the current version makes the newest remaining version of its family current again ("newest
   effective date wins", ADR 0006). If no version of the document should be served, forget every id in the family.
3. **Verify.** Run `scripts/verify_forget.py {id}`: it checks that no chunk, term statistic, vector, cache entry,
   snapshot entry, log line or exported span holds the document's text or canary, and that a search as a permitted
   principal no longer returns it. Expected output: zero hits.
4. **Rebuild the Explorer snapshot** if the document was in it (pull request from CI), so the public app drops it too.
5. **Tell the requester** it is done, with the tombstone time. Name what the platform cannot reach: the data owner's
   own source file, backups and CI artefacts made before the deletion (Actions artefacts expire after 30 days).
6. **Target:** within 24 hours of the request (SLO 7).

## B. Erase a person

1. Personal data is redacted at ingest (ADR 0007), so the index should not hold it. Confirm by searching the
   redaction report counts for the documents that mention the person (ask the data owner which ones), not by
   searching for the person's name through the API.
2. The source files are the data owner's: they remove or edit the entries, then re-ingest. The new version replaces
   the old (ADR 0006); then forget the superseded version early with part A instead of waiting for its retention.
3. If the detector missed the person's data (found in a chunk), treat it as a detector bug: add the case to the
   planted set, fix, re-ingest every affected document, and log it.
4. Answer the person within the legal deadline (one month under GDPR Article 12(3)), through the privacy lead.
