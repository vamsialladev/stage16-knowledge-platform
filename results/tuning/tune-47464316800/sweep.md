# Dev tuning sweep: rerank depth (tune-47464316800)

> Stage 16, simulated engagement. Dev queries only; selection rule in `scripts/tune_dev.py` (handoff A47).

- Commit `0caa302ffe2606e39a2092733c954af87a20a90d`, Actions run `47464316800`, 3 runs per depth.
- Runner (start): AMD EPYC 9V74 80-Core Processor, 4 CPUs; fixed rerank of 20 passages p50 168.9 ms, max 214.7 ms.
- Runner (end): AMD EPYC 9V74 80-Core Processor, 4 CPUs; fixed rerank of 20 passages p50 169.7 ms, max 252.8 ms.

| Rerank depth | Recall@5 (95% CI) | MRR@10 | p50 / p95 ms (worst run) | rerank p95 ms | keyword p95 ms | Missed |
|---|---|---|---|---|---|---|
| 5 | 0.865 (0.769 to 0.942) | 0.814 | 241.6 / 344.8 | 276.4 | 23.5 | d01, d04, d05, d07, d08, d29, d61 |
| 10 | 0.904 (0.808 to 0.981) | 0.827 | 443.7 / 587.1 | 558.8 | 23.7 | d04, d05, d07, d29, d61 |
| 15 | 0.904 (0.808 to 0.981) | 0.829 | 665.7 / 870.1 | 827.6 | 28.9 | d04, d05, d07, d29, d61 |
| 20 | 0.923 (0.846 to 0.981) | 0.848 | 903.2 / 1176.4 | 1146.2 | 25.0 | d04, d05, d07, d61 |
| 30 | 0.923 (0.846 to 0.981) | 0.848 | 1543.3 / 2247.0 | 2218.2 | 24.1 | d04, d05, d07, d61 |
| none (fusion only, same database; reference, not a choice) | 0.865 (0.769 to 0.942) | 0.737 | 20.8 / 48.1 | None | 23.2 | d01, d04, d05, d07, d08, d29, d61 |

**Rule's choice: depth 10** (within the 800 ms budget).
