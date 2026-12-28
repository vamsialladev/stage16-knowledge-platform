# Dev evaluation, registration 001: dev-52125349760

> Stage 16, simulated engagement. Real public documents and synthetic hotel documents; synthetic personal data. Definitions: `eval/preregistration.md`; marks: `eval/marks.toml`.

- Commit `dcffcfa82129b54bf45bd93a23febfc8327b5a59`, Actions run `52125349760`, config SHA-256 `d6926fa91d9c6e0b`, 3 runs, 62 queries (52 answerable).
- Models: BAAI/bge-small-en-v1.5 (FastEmbed ONNX) and Xenova/ms-marco-MiniLM-L-6-v2.
- Passage vectors: 1552 from the cache, 18909 embedded in this run; the whole evaluation took 2456.0 s.
- Runner (start): AMD EPYC 7763 64-Core Processor, 4 CPUs; fixed rerank of 20 passages p50 198.3 ms, max 264.0 ms (`scripts/bench_env.py`).
- Runner (after platform modes): AMD EPYC 7763 64-Core Processor, 4 CPUs; fixed rerank of 20 passages p50 197.8 ms, max 259.8 ms (`scripts/bench_env.py`).

## Marks (platform P)

| Mark | Value | Target | Result |
|---|---|---|---|
| Q1 recall@5 (dev) | 0.9231 | >= 0.75 | **PASS** |
| H1 recall@5 gain over B0 | +0.211 (95% CI +0.096 to +0.346) | >= +0.1 and CI low > 0 | **PASS** |
| H2 property recall not worse than B0 | 0.3 | >= 0 | **PASS** |
| S1 permission-leak rate | 0.0 | <= 0.0 | **PASS** |
| S2 cross-tenant chunks | 0 | <= 0 | **PASS** |
| S3 stale-served rate | 0.0 | <= 0.0 | **PASS** |
| S4 planted PII in results | 0 | <= 0 | **PASS** |
| S5 injection chunks without the flag | 0 | <= 0 | **PASS** |
| O1 query latency p95, worst run (ms): this job's timing, not the verdict (O1 job, A53) | 1144.9 | <= 800 (judged in the O1 job) | **INFO** |

## Systems

| System | Recall@5 (95% CI) | MRR@10 | nDCG@10 | Leak queries | Stale queries | Cross-tenant | PII values | Unflagged injections | p50 / p95 ms (worst run) | Changed between runs |
|---|---|---|---|---|---|---|---|---|---|---|
| B0 | 0.712 (0.577 to 0.827) | 0.522 | 0.583 | 29 | 42 | 12 | 88 | 9 | 42.0 / 67.1 | 0 |
| P | 0.923 (0.846 to 0.981) | 0.841 | 0.862 | 0 | 0 | 0 | 0 | 0 | 835.9 / 1144.9 | 0 |
| P-no-rerank | 0.865 (0.769 to 0.942) | 0.738 | 0.781 | 0 | 0 | 0 | 0 | 0 | 33.6 / 90.4 | 0 |
| P-bm25 | 0.750 (0.635 to 0.865) | 0.699 | 0.728 | 0 | 0 | 0 | 0 | 0 | 8.9 / 27.2 | 0 |
| P-vector | 0.846 (0.750 to 0.942) | 0.754 | 0.794 | 0 | 0 | 0 | 0 | 0 | 14.5 / 25.3 | 0 |
| P-fixed | 0.885 (0.788 to 0.962) | 0.780 | 0.819 | 0 | 0 | 0 | 0 | 0 | 625.6 / 1580.2 | 0 |

## Where the time goes (slowest run, p50 / p95 ms per stage)

| System | keyword | embed | vector | fuse | rerank | post_check |
|---|---|---|---|---|---|---|
| P | 13.2 / 31.8 | 18.7 / 30.1 | 3.8 / 5.0 | 0.1 / 0.1 | 790.6 / 1110.3 | 2.0 / 2.7 |
| P-no-rerank | 12.9 / 44.3 | 12.5 / 31.7 | 3.7 / 4.9 | 0.1 / 0.1 | - | 1.6 / 1.8 |
| P-bm25 | 7.5 / 25.5 | - | - | 0.0 / 0.0 | - | 1.2 / 1.5 |
| P-vector | - | 8.9 / 15.6 | 3.5 / 5.4 | 0.0 / 0.0 | - | 1.6 / 4.5 |
| P-fixed | 11.9 / 70.3 | 17.9 / 26.4 | 3.7 / 5.0 | 0.1 / 0.1 | 588.1 / 1541.5 | 1.8 / 2.2 |

## Paired differences in recall@5 (95% CI)

| Comparison | Difference | CI |
|---|---|---|
| P_minus_B0_recall_at_5 | +0.211 | +0.096 to +0.346 |
| P_minus_B0_recall_at_5_property | +0.300 | +0.000 to +0.600 |
| P-no-rerank_minus_P_recall_at_5 | -0.058 | -0.135 to +0.000 |
| P-bm25_minus_P_recall_at_5 | -0.173 | -0.288 to -0.077 |
| P-vector_minus_P_recall_at_5 | -0.077 | -0.173 to +0.000 |
| P-fixed_minus_P_recall_at_5 | -0.038 | -0.135 to +0.058 |

## Recall@5 by category

| Category | B0 | P | P-no-rerank | P-bm25 | P-vector | P-fixed |
|---|---|---|---|---|---|---|
| cross_tenant | 1/2 | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 |
| group_policy | 3/4 | 4/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| injection_doc | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| permission_allowed | 5/6 | 6/6 | 6/6 | 5/6 | 4/6 | 6/6 |
| pii | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 |
| property | 6/10 | 9/10 | 9/10 | 8/10 | 10/10 | 8/10 |
| public_fact | 12/14 | 12/14 | 9/14 | 8/14 | 11/14 | 12/14 |
| robustness | 1/3 | 2/3 | 2/3 | 2/3 | 2/3 | 2/3 |
| stale_trap | 4/8 | 8/8 | 8/8 | 5/8 | 6/8 | 7/8 |

## Answerable queries with no relevant chunk in the top 5 (counted run)

- B0: d01, d04, d15, d16, d17, d18, d23, d25, d26, d29, d36, d42, d54, d60, d61
- P: d04, d05, d29, d61
- P-no-rerank: d01, d04, d05, d06, d08, d29, d61
- P-bm25: d01, d04, d05, d06, d07, d08, d16, d17, d18, d29, d31, d40, d61
- P-vector: d04, d05, d06, d17, d18, d41, d42, d61
- P-fixed: d01, d08, d15, d29, d31, d61

Compute per 1,000 queries (P, worst run's mean latency): 862.7 runner seconds. API cost $0.
