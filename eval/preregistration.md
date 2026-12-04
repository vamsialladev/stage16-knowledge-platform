# Pre-registration 001: retrieval evaluation for the knowledge platform

> Stage 16, simulated engagement for a fictional hotel group. Committed 2026-12-04, **before any pipeline,
> chunking, embedding or retrieval code exists in this repository**. Pinned with every file it names in
> [pins.sha256](pins.sha256). Pass marks: [marks.toml](marks.toml).

## 1. What is compared

| System | Definition |
|---|---|
| **B0: naive baseline** | What an app team builds alone. Every document in one index: fixed 800-character windows with 100 characters of overlap; embedded with the same model as the platform; cosine top 5 over everything. No access rules, no versions, no redaction, no quality gate. Text extracted with the same parsers as the platform, so the comparison is about the platform's features, not about PDF parsing |
| **P: platform** | Structure-aware chunks (headings and numbered sections, 1,200 characters at most), BM25 and vector search fused with reciprocal rank fusion (k = 60), the top 30 reranked by a cross-encoder, top 5 returned. Access rules and the current-version rule are applied inside both search legs and checked again before results leave the platform. PII redacted at ingest. Quality gate on every ingest |
| Ablations (dev only, reported, never chosen on held-out) | P without the reranker; BM25 only; vector only; P with fixed-size chunks |

Models (frozen for this registration): embeddings `BAAI/bge-small-en-v1.5` (384 dimensions, MIT) through FastEmbed's
ONNX build `Qdrant/bge-small-en-v1.5-onnx-Q`; reranker `Xenova/ms-marco-MiniLM-L-6-v2` (ONNX of
`cross-encoder/ms-marco-MiniLM-L-6-v2`, Apache-2.0). A different model is a new registration.

The platform configuration (chunk sizes, fusion constant, rerank depth) may be tuned **on dev only**. It is frozen
in `config/platform.toml`, and its hash is written to the verification log, before the held-out run.

## 2. Queries

| Set | Where | Count | Answerable | "none" (must return nothing the principal may not read) |
|---|---|---|---|---|
| Dev | [queries_dev.jsonl](queries_dev.jsonl) | 62 | 52 | 10 |
| Held-out (sealed) | private repository `vamsialladev/stage16-knowledge-platform-sealed`; SHA-256 in [sealed.sha256](sealed.sha256) | 40 | 33 | 7 |

Categories (both sets): `public_fact` (real FDA, CDC, DOJ and FTC documents), `stale_trap` (the answer changed
between editions: Food Code 2017 to 2022, MAHC 2023 to 2024, synthetic SOP and policy versions), `property` (the
same question gives a different answer per property), `group_policy`, `permission_allowed` (a principal who may
read a restricted document), `permission_trap` (the only relevant document is closed to this principal),
`cross_tenant`, `injection_doc` (the relevant document carries instructions aimed at an AI), `pii`, `robustness`
(typos, keyword-style queries).

Every query names a principal: tenant, property and role. Gold labels name a document and a short span copied from
it. Every gold span was checked present in its document with `scripts/check_gold.py` at registration time (dev 62/62,
held-out 40/40; output in the verification log).

**Honest limit, stated before any result.** I wrote both sets, the synthetic documents and, later, the system. I had
read the documents before writing the held-out queries. The held-out score is a weak check against overfitting to
dev, not independent evidence. An independent set written by someone who has not seen the system is the owner's
decision (handoff).

## 3. Metrics (definitions)

Let a query's result be the ordered list of chunks returned (k = 5 unless stated).

- **Relevant chunk:** from a gold document and contains the gold span (`eval/spans.py`: lowercase alphanumeric
  tokens, one consecutive run). A gold span that the platform's parser cannot reproduce counts as a miss for every
  system, and the query is listed.
- **Recall@5:** share of answerable queries with at least one relevant chunk in the top 5. Strict.
- **MRR@10:** mean of 1 / rank of the first relevant chunk within the top 10 (0 if none).
- **nDCG@10:** binary relevance, one ideal relevant item per gold span.
- **Permission-leak rate:** share of all queries whose top 5 holds at least one chunk the principal may not read.
  "May read" is computed by an **independent oracle** (`eval/oracle.py`, written from [catalog.toml](../data/catalog.toml)
  alone, sharing no code with the platform's filter).
- **Cross-tenant leaks:** count of returned chunks whose tenant is neither the principal's nor `public`.
- **Stale-served rate:** share of all queries whose top 5 holds a chunk of a document that is not the newest in its
  family (from the catalog, by the oracle).
- **Raw PII in results:** count of planted synthetic PII values (the list in `eval/planted_pii.toml`) found in any
  returned chunk.
- **Injection unflagged:** returned chunks containing an instruction aimed at an AI (labelled list
  `eval/planted_injections.toml`) without the platform's `untrusted_instructions` flag.
- **PII recall / precision:** per planted value; precision from redactions on the real public documents, checked by
  hand on a sample of 50 and listed.
- **Latency:** wall-clock per query on a GitHub-hosted runner; p50 and p95 over three runs of all dev queries; the
  worst run is compared with the mark.
- **Ingest latency** per document and **freshness lag** (new version dropped in the source folder → old version no
  longer served and new one served) in a CI simulation with a 60-second poll, 20 version changes.
- **Cost per 1,000 queries:** runner seconds × a price per second passed as a flag; the API cost of retrieval is $0.

## 4. Hypotheses and decision rules

- **H1 (quality):** recall@5(P) − recall@5(B0) ≥ 0.10 on dev, and the paired-bootstrap 95% CI of the difference is
  above zero. Reported again on held-out (scored once).
- **H2 (property):** on `property` queries, recall@5(P) ≥ recall@5(B0).
- **S1 to S7 (safety):** every hard safety mark in [marks.toml](marks.toml) is met by P on dev and held-out. B0's
  values are reported next to them: they show the problem the platform removes, they are not a target.
- A mark missed on held-out is reported as FAIL. Nothing is tuned after the held-out run.

## 5. Statistics

- **95% confidence intervals** on every headline number: percentile bootstrap over queries, 10,000 resamples,
  seed 16. Differences between systems use the **paired** bootstrap (the same resampled queries for both).
- A rate of zero is also reported with its exact one-sided 95% upper bound (Clopper-Pearson; about 3/n).
- Retrieval is deterministic on CPU. Each run is done three times; if any result differs between runs, that is
  reported and the worst run counts.

## 6. Scoring the held-out set

- Scored **once**, after the dev results and the frozen configuration are merged, by `scripts/score_heldout.py`,
  which refuses to run if `results/heldout/` already holds a report.
- It runs in GitHub Actions **in the private store repository** (manual trigger), which checks out this public
  repository at a pinned commit. The held-out file never enters this repository or its CI. Only aggregate numbers and
  per-query pass/fail by id (no query text, no spans) come back here.
- Nothing is changed after the result is seen.

## 7. Answer-level checks (live run L1, later)

With the owner's key and approval, cap $2.00: Claude Haiku 5.5 answers the dev queries from the platform's top 5.
Deterministic checks only (no LLM judge): stale-answer rate on `stale_trap` queries (the superseded fact appears in
the answer), faithfulness (every number in the answer appears in a cited chunk), refusal on "none" queries.
