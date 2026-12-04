# Service level objectives

> Stage 16 knowledge platform. Objectives for a pilot with the group's own apps; measured in CI until there is real
> traffic. Each has an error budget and the action when it is spent.

| # | SLO | Objective (28-day window) | Measured by | When the budget is spent |
|---|---|---|---|---|
| 1 | **Zero permission leaks** | 0 results a caller may not read. Not a percentage: one leak is an incident | post-check incidents (ADR 0004); the oracle in CI on every pull request | Stop serving the affected tenant's restricted documents (fail closed), runbook [leak-report](runbooks/leak-report.md) |
| 2 | **Zero superseded results** | 0 results from a superseded version | post-check; CI stale-served metric | Same as 1, for the family affected |
| 3 | Search availability | 99.5% of requests answered without a server error | API metrics | Freeze feature changes; fix reliability first |
| 4 | Search latency | 95% of searches under 800 ms (k = 5, reranking on) | spans | Turn reranking off for the slowest tenant (ablation shows the cost in recall), then fix |
| 5 | Freshness | 95% of new versions served (and the old hidden) within 5 minutes of landing in the source | lineage event times vs. connector detection time | Check the connector; runbook [bad-ingest](runbooks/bad-ingest.md) |
| 6 | Ingest success | 99% of well-formed documents indexed on the first attempt; every failure quarantined with a reason | quality-gate results | Review the failing check; never relax it without a decision record |
| 7 | Deletion | 100% of "forget" requests complete and verified within 24 hours | tombstones vs. canary verification | Runbook [deletion-request](runbooks/deletion-request.md); report to the data owner |

Alerts page a person only for 1, 2 and 7 (a leak, a stale result, an overdue deletion). The rest go to the weekly
review. No alert carries document or query text.
