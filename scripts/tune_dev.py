"""Tuning sweep on dev only (registration 001 allows tuning chunk sizes, the fusion constant and the rerank depth on
dev; the configuration is frozen before the held-out run).

    KP_DATABASE_URL=postgresql://...@localhost:5432/kp python scripts/tune_dev.py --rerank-depths 5,10,15,20,30

Runs the platform (hybrid) on the 62 dev queries with each rerank depth, three runs each, real models, caches
cleared before every query, and scores it with the same code as ``eval_dev.py``.

**Selection rule, written before any sweep result (handoff A47):** among the depths whose worst-run p95 is within
the 800 ms mark, take the highest recall@5, then the highest MRR@10, then the lowest p95. If no depth meets the
mark, keep the registered default (30) and report O1 as FAIL. The rule picks; the owner can overrule it.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import os
import sys
import tomllib
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from eval import metrics, oracle  # noqa: E402
from scripts import bench_env, eval_dev  # noqa: E402

DEFAULT_DEPTH = 30


def choose(rows: list[dict[str, Any]], budget_ms: float) -> dict[str, Any]:
    """The pre-declared rule (module docstring). ``rows`` carry depth, recall, mrr and worst_p95_ms."""
    within = [r for r in rows if r["worst_p95_ms"] <= budget_ms]
    if not within:
        default = (
            next(r for r in rows if r["depth"] == DEFAULT_DEPTH)
            if any(r["depth"] == DEFAULT_DEPTH for r in rows)
            else None
        )
        return {"depth": DEFAULT_DEPTH, "met_budget": False, "row": default}
    best = sorted(within, key=lambda r: (-r["recall_at_5"], -r["mrr_at_10"], r["worst_p95_ms"]))[0]
    return {"depth": best["depth"], "met_budget": True, "row": best}


def markdown(report: dict[str, Any]) -> str:
    lines = [
        f"# Dev tuning sweep: rerank depth ({report['label']})",
        "",
        "> Stage 16, simulated engagement. Dev queries only; selection rule in `scripts/tune_dev.py` (handoff A47).",
        "",
        f"- Commit `{report['commit']}`, Actions run `{report['actions_run']}`, {report['runs']} runs per depth.",
        *[
            f"- Runner ({moment}): {env['cpu_model']}, {env['cpus']} CPUs; fixed rerank of 20 passages p50 "
            f"{env['rerank_20_passages']['p50_ms']} ms, max {env['rerank_20_passages']['max_ms']} ms."
            for moment, env in report.get("environment", {}).items()
        ],
        "",
        "| Rerank depth | Recall@5 (95% CI) | MRR@10 | p50 / p95 ms (worst run) | rerank p95 ms | keyword p95 ms |"
        " Missed |",
        "|---|---|---|---|---|---|---|",
    ]
    reference = [report["no_rerank"]] if report.get("no_rerank") else []
    for r in report["rows"] + reference:
        label = r["depth"] if r["depth"] else "none (fusion only, same database; reference, not a choice)"
        lines.append(
            f"| {label} | {r['recall_at_5']:.3f} ({r['recall_low']:.3f} to {r['recall_high']:.3f}) |"
            f" {r['mrr_at_10']:.3f} | {r['worst_p50_ms']} / {r['worst_p95_ms']} | {r['rerank_p95_ms']} |"
            f" {r['keyword_p95_ms']} | {', '.join(r.get('missed', []))} |"
        )
    c = report["choice"]
    verdict = "within" if c["met_budget"] else "no depth within"
    lines += ["", f"**Rule's choice: depth {c['depth']}** ({verdict} the {report['budget_ms']:.0f} ms budget)."]
    return "\n".join(lines) + "\n"


def row_for(depth: int, summary: dict[str, Any]) -> dict[str, Any]:
    p = summary["systems"]["P"]
    worst = max(p["latency_ms_per_run"], key=lambda x: x["p95"])
    stages = p["stage_ms_slowest_run"]
    return {
        "depth": depth,
        "recall_at_5": p["recall_at_5"]["estimate"],
        "recall_low": p["recall_at_5"]["low"],
        "recall_high": p["recall_at_5"]["high"],
        "mrr_at_10": p["mrr_at_10"]["estimate"],
        "worst_p50_ms": worst["p50"],
        "worst_p95_ms": worst["p95"],
        "rerank_p95_ms": stages.get("rerank", {}).get("p95"),
        "keyword_p95_ms": stages.get("keyword", {}).get("p95"),
        "results_changed_between_runs": p["results_changed_between_runs"],
        "missed": p["missed"],
    }


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - needs Postgres and the real models (CI)
    from eval.vector_cache import CachedEmbedder
    from kplatform import config, models
    from kplatform.access import Principal
    from kplatform.search import Searcher
    from kplatform.store import PgStore, is_local_dsn

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--rerank-depths", default="5,10,15,20,30")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--label", default="tune")
    parser.add_argument("--out", type=Path, default=ROOT / "results" / "tuning")
    parser.add_argument("--vector-cache", type=Path, default=ROOT / "vector-cache" / "vectors.sqlite")
    args = parser.parse_args(argv)
    dsn = os.environ.get("KP_DATABASE_URL", "")
    if not dsn or not is_local_dsn(dsn):
        print("FAIL  KP_DATABASE_URL must name a local database (localhost)", file=sys.stderr)
        return 2

    cfg = config.load()
    marks = tomllib.loads((ROOT / "eval" / "marks.toml").read_text("utf-8"))
    budget = float(marks["operations"]["query_latency_p95_ms_max"])
    queries = metrics.load_queries(ROOT / "eval" / "queries_dev.jsonl")
    catalog = oracle.load()
    pii, injections = metrics.load_planted_pii(), metrics.load_planted_injections()
    embedder = CachedEmbedder(
        models.FastEmbedder(cfg.embedding, cfg.embedding_dim, cfg.query_instruction), args.vector_cache, cfg.embedding
    )
    reranker = models.FastReranker(cfg.reranker)
    reranker.score("warm up", ["warm up"])
    environment = {"start": bench_env.snapshot(reranker.score)}  # A51
    store = PgStore(dsn)
    rows = []
    reference: dict[str, Any] | None = None
    problems: list[str] = []
    try:
        store.embed_pending(embedder)
        # The rerank depths, then fusion without the reranker on the same database as a reference row (not a choice)
        for depth, mode in [(int(d), "hybrid") for d in args.rerank_depths.split(",")] + [(0, "no_rerank")]:
            searcher = Searcher(store, embedder, reranker, dataclasses.replace(cfg.search, rerank_depth=depth or 30))

            def search(q: metrics.Query, s: Searcher = searcher, m: str = mode) -> tuple[Any, ...]:
                result = s.search(q.text, Principal(q.tenant, q.property, q.role), mode=m, k=eval_dev.DEPTH)
                return eval_dev.platform_hits(result, catalog), result.removed_by_post_check, result.timings_ms

            runs = eval_dev.collect(search, queries, args.runs, searcher.clear_caches)
            summary = eval_dev.summarise({"P": runs}, queries, catalog, pii, injections, marks)
            safety = summary["systems"]["P"]["safety"]
            if any(v["count"] for v in safety.values()):
                problems.append(f"{mode} depth {depth}: safety events {safety}")
            if mode == "hybrid":
                rows.append(row_for(depth, summary))
            else:
                reference = row_for(depth, summary)
        environment["end"] = bench_env.snapshot(reranker.score)
    finally:
        store.close()
        embedder.close()

    report = {
        "label": args.label,
        "commit": os.environ.get("GITHUB_SHA", "local"),
        "actions_run": os.environ.get("GITHUB_RUN_ID", "local"),
        "config_sha256": config.digest(),
        "runs": args.runs,
        "budget_ms": budget,
        "environment": environment,
        "rows": rows,
        "no_rerank": reference,
        "choice": choose(rows, budget),
        "problems": problems,
    }
    target = args.out / args.label
    target.mkdir(parents=True, exist_ok=True)
    (target / "sweep.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    (target / "sweep.md").write_text(markdown(report), encoding="utf-8", newline="\n")
    print(markdown(report))
    for problem in problems:
        print(f"FAIL  {problem}", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
