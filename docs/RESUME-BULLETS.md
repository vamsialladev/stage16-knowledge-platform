# Résumé bullets: Stage 16, AI Data and Knowledge Platform

> Independent project: a simulated client engagement for a fictional hotel group. Synthetic hotel documents and
> personal data; real public-domain regulations. No production users. Every number below is traceable to a row of
> [verification-log.md](verification-log.md) (row numbers in brackets) and a GitHub Actions run.

Simulated hotel-group engagement; synthetic personal data; live demo at vamsialla.com.

- Built a multi-tenant RAG search platform (Postgres/pgvector, hybrid BM25 + vector, cross-encoder rerank, FastAPI)
  with tenant, role and version rules enforced in SQL. On a sealed held-out set scored once, it reached recall@5
  0.879 vs 0.697 for naive RAG, with 0 permission leaks and 0 stale results (naive RAG had 16 and 23 of 40). [34]
- Met an 800 ms p95 search target (714.5 ms) by fixing the measurement, not the target. I added a CI runner-speed
  gate after finding about 1.9× benchmark variance between runners, chose rerank depth by a rule written in advance,
  and documented the cost (recall 0.923 → 0.904). [31, 32]
- Shipped privacy controls with proof: PII redaction before indexing (rules + spaCy NER, 96.5% recall vs a 95%
  target on synthetic records), a verified "right to be forgotten" across tables, traces and logs (0 canary hits in
  3 runs), and 75 planted-bug tests. [29, 24, 37]
