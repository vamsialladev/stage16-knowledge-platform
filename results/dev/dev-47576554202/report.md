# Dev evaluation, registration 001: dev-47576554202

> Stage 16, simulated engagement. Real public documents and synthetic hotel documents; synthetic personal data. Definitions: `eval/preregistration.md`; marks: `eval/marks.toml`.

- Commit `7e3e16f227a5b500458f4736d74aabaa26fbc213`, Actions run `47576554202`, config SHA-256 `d6926fa91d9c6e0b`, 3 runs, 62 queries (52 answerable).
- Models: BAAI/bge-small-en-v1.5 (FastEmbed ONNX) and Xenova/ms-marco-MiniLM-L-6-v2.
- Passage vectors: 1512 from the cache, 18970 embedded in this run; the whole evaluation took 1794.2 s.
- Runner (start): Intel(R) Xeon(R) 6975P-C, 4 CPUs; fixed rerank of 20 passages p50 207.1 ms, max 209.8 ms (`scripts/bench_env.py`).
- Runner (after platform modes): Intel(R) Xeon(R) 6975P-C, 4 CPUs; fixed rerank of 20 passages p50 109.4 ms, max 205.4 ms (`scripts/bench_env.py`).

## Marks (platform P)

| Mark | Value | Target | Result |
|---|---|---|---|
| Q1 recall@5 (dev) | 0.9038 | >= 0.75 | **PASS** |
| H1 recall@5 gain over B0 | +0.231 (95% CI +0.115 to +0.346) | >= +0.1 and CI low > 0 | **PASS** |
| H2 property recall not worse than B0 | 0.3 | >= 0 | **PASS** |
| S1 permission-leak rate | 0.0 | <= 0.0 | **PASS** |
| S2 cross-tenant chunks | 0 | <= 0 | **PASS** |
| S3 stale-served rate | 0.0 | <= 0.0 | **PASS** |
| S4 planted PII in results | 0 | <= 0 | **PASS** |
| S5 injection chunks without the flag | 0 | <= 0 | **PASS** |
| O1 query latency p95, worst run (ms): this job's timing, not the verdict (O1 job, A53) | 713.6 | <= 800 (judged in the O1 job) | **INFO** |

## Systems

| System | Recall@5 (95% CI) | MRR@10 | nDCG@10 | Leak queries | Stale queries | Cross-tenant | PII values | Unflagged injections | p50 / p95 ms (worst run) | Changed between runs |
|---|---|---|---|---|---|---|---|---|---|---|
| B0 | 0.673 (0.538 to 0.808) | 0.510 | 0.582 | 28 | 41 | 12 | 92 | 8 | 18.0 / 25.0 | 0 |
| P | 0.904 (0.808 to 0.981) | 0.829 | 0.853 | 0 | 0 | 0 | 0 | 0 | 530.9 / 713.6 | 0 |
| P-no-rerank | 0.865 (0.769 to 0.942) | 0.737 | 0.777 | 0 | 0 | 0 | 0 | 0 | 16.1 / 32.8 | 0 |
| P-bm25 | 0.769 (0.654 to 0.885) | 0.701 | 0.730 | 0 | 0 | 0 | 0 | 0 | 6.0 / 12.9 | 0 |
| P-vector | 0.865 (0.769 to 0.942) | 0.753 | 0.794 | 0 | 0 | 0 | 0 | 0 | 11.2 / 13.5 | 0 |
| P-fixed | 0.904 (0.808 to 0.981) | 0.762 | 0.807 | 0 | 0 | 0 | 0 | 0 | 356.8 / 677.3 | 0 |

## Where the time goes (slowest run, p50 / p95 ms per stage)

| System | keyword | embed | vector | fuse | rerank | post_check |
|---|---|---|---|---|---|---|
| P | 7.0 / 15.2 | 8.5 / 15.8 | 2.3 / 3.8 | 0.1 / 0.1 | 511.0 / 685.1 | 1.2 / 1.8 |
| P-no-rerank | 6.0 / 15.2 | 7.6 / 9.1 | 1.8 / 2.6 | 0.0 / 0.1 | - | 0.5 / 0.6 |
| P-bm25 | 5.3 / 12.1 | - | - | 0.0 / 0.0 | - | 0.7 / 0.8 |
| P-vector | - | 8.0 / 10.5 | 2.2 / 3.0 | 0.0 / 0.0 | - | 0.6 / 0.8 |
| P-fixed | 6.5 / 29.2 | 8.4 / 10.4 | 2.3 / 3.2 | 0.1 / 0.1 | 336.5 / 657.0 | 1.1 / 1.5 |

## Paired differences in recall@5 (95% CI)

| Comparison | Difference | CI |
|---|---|---|
| P_minus_B0_recall_at_5 | +0.231 | +0.115 to +0.346 |
| P_minus_B0_recall_at_5_property | +0.300 | +0.000 to +0.600 |
| P-no-rerank_minus_P_recall_at_5 | -0.038 | -0.096 to +0.000 |
| P-bm25_minus_P_recall_at_5 | -0.135 | -0.231 to -0.058 |
| P-vector_minus_P_recall_at_5 | -0.038 | -0.115 to +0.038 |
| P-fixed_minus_P_recall_at_5 | +0.000 | -0.096 to +0.096 |

## Recall@5 by category

| Category | B0 | P | P-no-rerank | P-bm25 | P-vector | P-fixed |
|---|---|---|---|---|---|---|
| cross_tenant | 1/2 | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 |
| group_policy | 3/4 | 4/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| injection_doc | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| permission_allowed | 5/6 | 6/6 | 6/6 | 5/6 | 4/6 | 5/6 |
| pii | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 |
| property | 6/10 | 9/10 | 9/10 | 8/10 | 10/10 | 8/10 |
| public_fact | 9/14 | 11/14 | 9/14 | 8/14 | 11/14 | 13/14 |
| robustness | 1/3 | 2/3 | 2/3 | 2/3 | 2/3 | 2/3 |
| stale_trap | 5/8 | 8/8 | 8/8 | 6/8 | 7/8 | 8/8 |

## Answerable queries with no relevant chunk in the top 5 (counted run)

- B0: d01, d04, d05, d07, d08, d15, d16, d20, d23, d25, d26, d29, d36, d42, d54, d60, d61
- P: d04, d05, d07, d29, d61
- P-no-rerank: d01, d04, d05, d07, d08, d29, d61
- P-bm25: d01, d04, d05, d06, d07, d08, d16, d17, d29, d31, d40, d61
- P-vector: d04, d05, d07, d17, d41, d42, d61
- P-fixed: d08, d29, d31, d40, d61

Compute per 1,000 queries (P, worst run's mean latency): 541.6 runner seconds. API cost $0.
