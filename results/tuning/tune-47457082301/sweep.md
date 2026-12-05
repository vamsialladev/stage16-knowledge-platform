# Dev tuning sweep: rerank depth (tune-47457082301)

> Stage 16, simulated engagement. Dev queries only; selection rule in `scripts/tune_dev.py` (handoff A47).

- Commit `934f374f0eaa91def7a94417ca3b5d1406b4a8cf`, Actions run `47457082301`, 3 runs per depth.

| Rerank depth | Recall@5 (95% CI) | MRR@10 | p50 / p95 ms (worst run) | rerank p95 ms | keyword p95 ms | Missed |
|---|---|---|---|---|---|---|
| 5 | 0.865 (0.769 to 0.942) | 0.814 | 97.5 / 144.8 | 120.5 | 15.2 | d01, d04, d05, d07, d08, d29, d61 |
| 10 | 0.904 (0.808 to 0.981) | 0.827 | 199.5 / 303.3 | 268.6 | 14.0 | d04, d05, d07, d29, d61 |
| 15 | 0.904 (0.808 to 0.981) | 0.829 | 309.3 / 443.5 | 420.2 | 16.9 | d04, d05, d07, d29, d61 |
| 20 | 0.923 (0.846 to 0.981) | 0.848 | 463.3 / 619.1 | 601.4 | 15.0 | d04, d05, d07, d61 |
| 30 | 0.923 (0.846 to 0.981) | 0.848 | 813.0 / 1190.6 | 1165.8 | 17.5 | d04, d05, d07, d61 |
| none (fusion only, same database; reference, not a choice) | 0.865 (0.769 to 0.942) | 0.737 | 13.1 / 26.9 | None | 15.6 | d01, d04, d05, d07, d08, d29, d61 |

**Rule's choice: depth 20** (within the 800 ms budget).
