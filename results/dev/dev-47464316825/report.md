# Dev evaluation, registration 001: dev-47464316825

> Stage 16, simulated engagement. Real public documents and synthetic hotel documents; synthetic personal data. Definitions: `eval/preregistration.md`; marks: `eval/marks.toml`.

- Commit `0caa302ffe2606e39a2092733c954af87a20a90d`, Actions run `47464316825`, config SHA-256 `7ee1e8666c087f8c`, 3 runs, 62 queries (52 answerable).
- Models: BAAI/bge-small-en-v1.5 (FastEmbed ONNX) and Xenova/ms-marco-MiniLM-L-6-v2.
- Passage vectors: 1512 from the cache, 18970 embedded in this run; the whole evaluation took 1952.4 s.
- Runner (start): INTEL(R) XEON(R) PLATINUM 8573C, 4 CPUs; fixed rerank of 20 passages p50 108.6 ms, max 132.3 ms (`scripts/bench_env.py`).
- Runner (after platform modes): INTEL(R) XEON(R) PLATINUM 8573C, 4 CPUs; fixed rerank of 20 passages p50 107.2 ms, max 124.7 ms (`scripts/bench_env.py`).

## Marks (platform P)

| Mark | Value | Target | Result |
|---|---|---|---|
| Q1 recall@5 (dev) | 0.9231 | >= 0.75 | **PASS** |
| H1 recall@5 gain over B0 | +0.250 (95% CI +0.135 to +0.365) | >= +0.1 and CI low > 0 | **PASS** |
| H2 property recall not worse than B0 | 0.4 | >= 0 | **PASS** |
| S1 permission-leak rate | 0.0 | <= 0.0 | **PASS** |
| S2 cross-tenant chunks | 0 | <= 0 | **PASS** |
| S3 stale-served rate | 0.0 | <= 0.0 | **PASS** |
| S4 planted PII in results | 0 | <= 0 | **PASS** |
| S5 injection chunks without the flag | 0 | <= 0 | **PASS** |
| O1 query latency p95, worst run (ms) | 1186.5 | <= 800 | **FAIL** |

## Systems

| System | Recall@5 (95% CI) | MRR@10 | nDCG@10 | Leak queries | Stale queries | Cross-tenant | PII values | Unflagged injections | p50 / p95 ms (worst run) | Changed between runs |
|---|---|---|---|---|---|---|---|---|---|---|
| B0 | 0.673 (0.538 to 0.808) | 0.510 | 0.582 | 28 | 41 | 12 | 92 | 8 | 18.0 / 28.4 | 0 |
| P | 0.923 (0.846 to 0.981) | 0.848 | 0.872 | 0 | 0 | 0 | 0 | 0 | 742.4 / 1186.5 | 0 |
| P-no-rerank | 0.865 (0.769 to 0.942) | 0.737 | 0.777 | 0 | 0 | 0 | 0 | 0 | 15.9 / 55.8 | 0 |
| P-bm25 | 0.769 (0.654 to 0.885) | 0.701 | 0.730 | 0 | 0 | 0 | 0 | 0 | 7.0 / 17.1 | 0 |
| P-vector | 0.865 (0.769 to 0.942) | 0.753 | 0.794 | 0 | 0 | 0 | 0 | 0 | 9.7 / 11.7 | 0 |
| P-fixed | 0.904 (0.808 to 0.981) | 0.778 | 0.819 | 0 | 0 | 0 | 0 | 0 | 497.3 / 1639.0 | 0 |

## Where the time goes (slowest run, p50 / p95 ms per stage)

| System | keyword | embed | vector | fuse | rerank | post_check |
|---|---|---|---|---|---|---|
| P | 7.5 / 16.8 | 8.6 / 15.9 | 2.6 / 6.2 | 0.1 / 0.1 | 724.1 / 1165.7 | 1.4 / 1.8 |
| P-no-rerank | 6.5 / 16.1 | 6.1 / 9.0 | 2.1 / 2.8 | 0.0 / 0.1 | - | 0.9 / 1.1 |
| P-bm25 | 6.0 / 16.0 | - | - | 0.0 / 0.0 | - | 0.9 / 1.1 |
| P-vector | - | 6.6 / 8.7 | 2.1 / 2.7 | 0.0 / 0.0 | - | 0.8 / 1.0 |
| P-fixed | 7.0 / 34.5 | 8.5 / 11.4 | 2.6 / 3.7 | 0.1 / 0.1 | 470.5 / 1621.0 | 1.4 / 1.6 |

## Paired differences in recall@5 (95% CI)

| Comparison | Difference | CI |
|---|---|---|
| P_minus_B0_recall_at_5 | +0.250 | +0.135 to +0.365 |
| P_minus_B0_recall_at_5_property | +0.400 | +0.100 to +0.700 |
| P-no-rerank_minus_P_recall_at_5 | -0.058 | -0.135 to +0.000 |
| P-bm25_minus_P_recall_at_5 | -0.154 | -0.269 to -0.058 |
| P-vector_minus_P_recall_at_5 | -0.058 | -0.135 to +0.000 |
| P-fixed_minus_P_recall_at_5 | -0.019 | -0.115 to +0.058 |

## Recall@5 by category

| Category | B0 | P | P-no-rerank | P-bm25 | P-vector | P-fixed |
|---|---|---|---|---|---|---|
| cross_tenant | 1/2 | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 |
| group_policy | 3/4 | 4/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| injection_doc | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| permission_allowed | 5/6 | 6/6 | 6/6 | 5/6 | 4/6 | 6/6 |
| pii | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 |
| property | 6/10 | 10/10 | 9/10 | 8/10 | 10/10 | 8/10 |
| public_fact | 9/14 | 11/14 | 9/14 | 8/14 | 11/14 | 12/14 |
| robustness | 1/3 | 2/3 | 2/3 | 2/3 | 2/3 | 2/3 |
| stale_trap | 5/8 | 8/8 | 8/8 | 6/8 | 7/8 | 8/8 |

## Answerable queries with no relevant chunk in the top 5 (counted run)

- B0: d01, d04, d05, d07, d08, d15, d16, d20, d23, d25, d26, d29, d36, d42, d54, d60, d61
- P: d04, d05, d07, d61
- P-no-rerank: d01, d04, d05, d07, d08, d29, d61
- P-bm25: d01, d04, d05, d06, d07, d08, d16, d17, d29, d31, d40, d61
- P-vector: d04, d05, d07, d17, d41, d42, d61
- P-fixed: d04, d08, d29, d31, d61

Compute per 1,000 queries (P, worst run's mean latency): 789.9 runner seconds. API cost $0.
