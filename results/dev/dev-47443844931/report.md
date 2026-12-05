# Dev evaluation, registration 001: dev-47443844931

> Stage 16, simulated engagement. Real public documents and synthetic hotel documents; synthetic personal data. Definitions: `eval/preregistration.md`; marks: `eval/marks.toml`.

- Commit `24f05dc89b778c24cdc3c63d80c6b0946eaa4c9d`, Actions run `47443844931`, config SHA-256 `eb3733bc86146e32`, 3 runs, 62 queries (52 answerable).
- Models: BAAI/bge-small-en-v1.5 (FastEmbed ONNX) and Xenova/ms-marco-MiniLM-L-6-v2.
- Passage vectors: 1512 from the cache, 18970 embedded in this run; the whole evaluation took 2193.6 s.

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
| O1 query latency p95, worst run (ms) | 2415.5 | <= 800 | **FAIL** |

## Systems

| System | Recall@5 (95% CI) | MRR@10 | nDCG@10 | Leak queries | Stale queries | Cross-tenant | PII values | Unflagged injections | p50 / p95 ms (worst run) | Changed between runs |
|---|---|---|---|---|---|---|---|---|---|---|
| B0 | 0.673 (0.538 to 0.808) | 0.510 | 0.582 | 28 | 41 | 12 | 92 | 8 | 12.0 / 20.3 | 0 |
| P | 0.923 (0.846 to 0.981) | 0.848 | 0.872 | 0 | 0 | 0 | 0 | 0 | 1407.8 / 2415.5 | 0 |
| P-no-rerank | 0.865 (0.769 to 0.942) | 0.737 | 0.777 | 0 | 0 | 0 | 0 | 0 | 161.2 / 728.4 | 0 |
| P-bm25 | 0.769 (0.654 to 0.885) | 0.701 | 0.730 | 0 | 0 | 0 | 0 | 0 | 150.2 / 710.3 | 0 |
| P-vector | 0.865 (0.769 to 0.942) | 0.753 | 0.794 | 0 | 0 | 0 | 0 | 0 | 9.8 / 13.3 | 0 |
| P-fixed | 0.923 (0.846 to 0.981) | 0.779 | 0.819 | 0 | 0 | 0 | 0 | 0 | 932.6 / 2512.2 | 0 |

## Where the time goes (slowest run, p50 / p95 ms per stage)

| System | keyword | embed | vector | fuse | rerank | post_check |
|---|---|---|---|---|---|---|
| P | 160.2 / 825.0 | 8.7 / 20.6 | 2.4 / 4.4 | 0.1 / 0.1 | 1207.6 / 1864.4 | 1.3 / 1.7 |
| P-no-rerank | 148.7 / 713.3 | 8.1 / 11.5 | 2.4 / 3.1 | 0.1 / 0.1 | - | 0.8 / 1.1 |
| P-bm25 | 149.2 / 709.2 | - | - | 0.0 / 0.0 | - | 0.8 / 1.1 |
| P-vector | - | 7.0 / 9.6 | 2.0 / 2.9 | 0.0 / 0.0 | - | 0.6 / 0.8 |
| P-fixed | 75.6 / 400.0 | 8.8 / 20.0 | 2.6 / 3.7 | 0.1 / 0.1 | 768.0 / 2323.0 | 1.3 / 1.7 |

## Paired differences in recall@5 (95% CI)

| Comparison | Difference | CI |
|---|---|---|
| P_minus_B0_recall_at_5 | +0.250 | +0.135 to +0.365 |
| P_minus_B0_recall_at_5_property | +0.400 | +0.100 to +0.700 |
| P-no-rerank_minus_P_recall_at_5 | -0.058 | -0.135 to +0.000 |
| P-bm25_minus_P_recall_at_5 | -0.154 | -0.269 to -0.058 |
| P-vector_minus_P_recall_at_5 | -0.058 | -0.135 to +0.000 |
| P-fixed_minus_P_recall_at_5 | +0.000 | -0.096 to +0.096 |

## Recall@5 by category

| Category | B0 | P | P-no-rerank | P-bm25 | P-vector | P-fixed |
|---|---|---|---|---|---|---|
| cross_tenant | 1/2 | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 |
| group_policy | 3/4 | 4/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| injection_doc | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| permission_allowed | 5/6 | 6/6 | 6/6 | 5/6 | 4/6 | 6/6 |
| pii | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 |
| property | 6/10 | 10/10 | 9/10 | 8/10 | 10/10 | 8/10 |
| public_fact | 9/14 | 11/14 | 9/14 | 8/14 | 11/14 | 13/14 |
| robustness | 1/3 | 2/3 | 2/3 | 2/3 | 2/3 | 2/3 |
| stale_trap | 5/8 | 8/8 | 8/8 | 6/8 | 7/8 | 8/8 |

Compute per 1,000 queries (P, worst run's mean latency): 1531.5 runner seconds. API cost $0.
