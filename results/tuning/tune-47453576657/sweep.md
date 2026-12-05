# Dev tuning sweep: rerank depth (tune-47453576657)

> Stage 16, simulated engagement. Dev queries only; selection rule in `scripts/tune_dev.py` (handoff A47).

- Commit `40670a55743aadf8161e69ff4f59d23a86662c2e`, Actions run `47453576657`, 3 runs per depth.

| Rerank depth | Recall@5 (95% CI) | MRR@10 | p50 / p95 ms (worst run) | rerank p95 ms | keyword p95 ms | Missed |
|---|---|---|---|---|---|---|
| 5 | 0.846 (0.750 to 0.942) | 0.798 | 125.0 / 179.6 | 115.4 | 53.9 | d01, d04, d05, d07, d08, d29, d31, d61 |
| 10 | 0.904 (0.808 to 0.981) | 0.827 | 202.5 / 269.3 | 237.2 | 19.4 | d04, d05, d07, d29, d61 |
| 15 | 0.904 (0.808 to 0.981) | 0.829 | 306.8 / 434.0 | 385.3 | 18.0 | d04, d05, d07, d29, d61 |
| 20 | 0.923 (0.846 to 0.981) | 0.848 | 431.2 / 561.3 | 532.3 | 15.2 | d04, d05, d07, d61 |
| 30 | 0.923 (0.846 to 0.981) | 0.848 | 742.8 / 1263.2 | 1212.8 | 18.2 | d04, d05, d07, d61 |

**Rule's choice: depth 20** (within the 800 ms budget).
