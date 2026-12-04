# 0004: Deny-by-default access inside both search legs, a post-check, and an independent oracle

**Context.** Filtering after retrieval ("search everything, drop what the user can't see") leaks through ranking and
counts, and returns fewer than k results. Filtering only in the vector leg leaves the keyword leg open. A single
filter, tested only by its own author's tests, can be wrong in a way the tests share.

**Decision.**

- The rule: tenant matches (or the document is `public` and classified public) AND property listed (or `*`) AND role
  listed AND the document is the current version. A missing field means no access; such documents are quarantined at
  ingest and never indexed.
- The rule is applied **inside** the SQL of both legs (pre-filtering), so ranking only ever sees permitted chunks.
- A second, separate check runs on the final list before it leaves the platform. If it ever removes a chunk, that is
  logged as a security incident (it should be impossible) and the result is returned without the chunk.
- Scoring uses `eval/oracle.py`, written from the catalogue alone, sharing no code with the platform.
- The Explorer's snapshot is partitioned by tenant; a visitor's index partition never holds another tenant's chunks.

**Trade-off.** Pre-filtering with HNSW can return fewer than k candidates when the filter is very selective
(pgvector's iterative scan or an exact scan for small partitions handles it; measured). Two checks cost a little
latency.

**Result.** To be shown by S1/S2 = 0 on every query, and planted bugs in each leg and in the post-check.
