# 0002: Postgres + pgvector as the one store; BM25 in SQL; an in-memory twin

**Context.** The platform needs documents, versions, access rules, chunks, vectors, keyword statistics, lineage and
deletion tombstones, with access and version rules enforced in the same query as the search. Separate stores (a
vector database plus a search engine plus a metadata database) make a consistent "current and permitted" filter and a
complete deletion harder. The group's apps already use Postgres (Neon in Stage 4). The Explorer must run on a free
host without a database.

**Decision.**

- Postgres 17 with pgvector (HNSW, cosine) is the system of record and the search engine.
- BM25 (k1 = 1.2, b = 0.75) is computed in SQL from a `chunk_terms` table (chunk, term, frequency) and per-chunk
  lengths, so the keyword leg is real BM25 and filters join the same `chunks` row as the vector leg. Postgres's own
  `ts_rank` is not BM25 and is not used.
- An in-memory backend (NumPy vectors, the same BM25 formula in Python) serves the Explorer from a snapshot. A parity
  test in CI requires both backends to return the same ranked ids for every dev query.

**Trade-off.** BM25 in SQL is slower than a search engine at large scale; one Postgres is one failure domain. Both are
named in ARCHITECTURE's scaling path (Roadmap: a BM25 extension or a dedicated engine, read replicas, partitioning by
tenant).

**Result.** To be measured: query latency p95 (mark ≤ 800 ms) and backend parity on all dev queries.
