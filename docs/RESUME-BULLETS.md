# Résumé bullets: Stage 16, AI Data and Knowledge Platform

> Independent project: a simulated client engagement for a fictional hotel group. Synthetic hotel documents and
> personal data; real public-domain regulations. No production users. Every number below is traceable to a row of
> [verification-log.md](verification-log.md) (row numbers in brackets) and a GitHub Actions run.

- Built a multi-tenant document search platform for a simulated hotel group's AI apps (Python, Postgres with
  pgvector, hybrid BM25 and vector search, cross-encoder rerank, FastAPI), with tenant, property, role and
  current-version rules inside the SQL plus a post-check. On 40 sealed held-out questions scored once, recall@5 was
  0.879 against 0.697 for a naive RAG index, with 0 permission leaks and 0 stale versions against 16 and 23 of 40
  for the naive index [34].
- Wrote the pass marks before the code and fixed the measurement, not the number: when CI runners differed in speed
  (reranker benchmark 104.8 ms on one runner, 194.7 and 198.9 ms on others), added a runner check that refuses a
  slow machine before timing. The first valid run met the 800 ms p95 search target at 714.5 ms with rerank depth 15,
  chosen by a rule written in advance, and the cost was recorded: one retrieval miss, dev recall@5 0.923 to 0.904
  [31, 32].
- Built privacy and deletion controls with proof: personal data redacted before indexing (rules plus a spaCy NER
  model; 96.5% recall on generated synthetic records against a 95% mark) [29], a "forget" verified with a canary
  across every table, trace span and log line (0 hits in 3 runs) [24], and 75 planted bugs, each caught by a
  failing test [37]; built a read-only results explorer in which every figure quotes its log row and run.
