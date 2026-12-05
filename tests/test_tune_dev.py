from __future__ import annotations

from scripts import tune_dev


def row(depth: int, recall: float, mrr: float, p95: float) -> dict:
    return {"depth": depth, "recall_at_5": recall, "mrr_at_10": mrr, "worst_p95_ms": p95}


def test_the_rule_takes_the_best_recall_within_the_budget() -> None:
    rows = [row(5, 0.88, 0.80, 400), row(10, 0.90, 0.82, 650), row(20, 0.92, 0.85, 900), row(30, 0.92, 0.85, 1800)]
    choice = tune_dev.choose(rows, 800)
    assert choice["depth"] == 10 and choice["met_budget"]


def test_ties_go_to_mrr_then_to_speed() -> None:
    rows = [row(5, 0.90, 0.80, 300), row(10, 0.90, 0.84, 700), row(15, 0.90, 0.84, 760)]
    assert tune_dev.choose(rows, 800)["depth"] == 10


def test_no_depth_within_budget_keeps_the_registered_default() -> None:
    rows = [row(5, 0.88, 0.80, 900), row(30, 0.92, 0.85, 2400)]
    choice = tune_dev.choose(rows, 800)
    assert choice == {"depth": 30, "met_budget": False, "row": rows[1]}


def test_a_sweep_row_lists_the_missed_queries() -> None:
    import tomllib
    from pathlib import Path

    from eval import metrics, oracle
    from scripts import eval_dev

    root = Path(__file__).resolve().parent.parent
    queries = metrics.load_queries(root / "eval" / "queries_dev.jsonl")
    catalog = oracle.load()
    marks = tomllib.loads((root / "eval" / "marks.toml").read_text("utf-8"))

    def hits(q: metrics.Query) -> tuple:
        if not q.answerable or q.id == "d01":
            return [], 0, {"rerank": 5.0, "keyword": 2.0}
        g = q.gold[0]
        return [metrics.Hit(g.doc, g.span, catalog[g.doc]["tenant"])], 0, {"rerank": 5.0, "keyword": 2.0}

    runs = eval_dev.collect(hits, queries, 1, lambda: None)
    summary = eval_dev.summarise({"P": runs}, queries, catalog, [], [], marks)
    r = tune_dev.row_for(10, summary)
    assert r["missed"] == ["d01"] and r["rerank_p95_ms"] == 5.0 and r["keyword_p95_ms"] == 2.0


def test_the_sweep_table_renders() -> None:
    rows = [
        {
            **row(10, 0.9, 0.8, 700),
            "recall_low": 0.8,
            "recall_high": 0.97,
            "worst_p50_ms": 400,
            "rerank_p95_ms": 500,
            "keyword_p95_ms": 150,
            "results_changed_between_runs": [],
        },
    ]
    report = {
        "label": "t",
        "commit": "c",
        "actions_run": "r",
        "runs": 3,
        "budget_ms": 800.0,
        "environment": {
            "end": {"cpu_model": "Test CPU", "cpus": 4, "rerank_20_passages": {"p50_ms": 9.5, "max_ms": 12}}
        },
        "rows": rows,
        "choice": tune_dev.choose(rows, 800),
    }
    text = tune_dev.markdown(report)
    assert "| 10 | 0.900 (0.800 to 0.970) |" in text and "Rule's choice: depth 10" in text
    assert "- Runner (end): Test CPU, 4 CPUs; fixed rerank of 20 passages p50 9.5 ms, max 12 ms." in text
    report["no_rerank"] = {**rows[0], "depth": 0, "missed": ["d04"]}
    text = tune_dev.markdown(report)
    assert "| none (fusion only, same database; reference, not a choice) | 0.900" in text and "| d04 |" in text
