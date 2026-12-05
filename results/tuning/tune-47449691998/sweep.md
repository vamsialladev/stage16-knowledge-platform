# Dev tuning sweep: rerank depth (tune-47449691998)

> Stage 16, simulated engagement. Dev queries only; selection rule in `scripts/tune_dev.py` (handoff A47).

- Commit `57bf8381afcd9f4ff49fb187c3f5002abb9815c5`, Actions run `47449691998`, 3 runs per depth.

| Rerank depth | Recall@5 (95% CI) | MRR@10 | p50 / p95 ms (worst run) | rerank p95 ms | keyword p95 ms |
|---|---|---|---|---|---|
| 5 | 0.846 (0.750 to 0.942) | 0.790 | 329.3 / 788.6 | 281.7 | 513.4 |
| 10 | 0.904 (0.808 to 0.981) | 0.827 | 551.0 / 992.0 | 571.1 | 495.0 |
| 15 | 0.904 (0.808 to 0.981) | 0.829 | 790.1 / 1298.4 | 833.3 | 496.3 |
| 20 | 0.923 (0.846 to 0.981) | 0.848 | 1002.6 / 1646.1 | 1126.6 | 514.1 |
| 30 | 0.923 (0.846 to 0.981) | 0.848 | 1671.2 / 2442.2 | 2185.0 | 509.0 |

**Rule's choice: depth 5** (within the 800 ms budget).
