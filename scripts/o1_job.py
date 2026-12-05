"""O1 query latency: the rerank-depth sweep and the verdict in ONE job, on one runner (amendment A53, 2026-12-05).

    KP_DATABASE_URL=postgresql://...@localhost:5432/kp python scripts/o1_job.py

The O1 mark (p95 <= 800 ms, worst of three runs of the 62 dev queries) is unchanged. Only the measurement changed,
after PR #11 showed GitHub runners differ (fixed reranker benchmark: Intel Xeon 8573C 108 ms, AMD EPYC 9V74 169 ms)
and depth 20 measured 561 to 1,176 ms p95 depending on the job:

1. **Settle before every timing:** ``VACUUM ANALYZE``, then the fixed reranker benchmark (``scripts/bench_env.py``)
   right before the queries are timed. A runner whose benchmark p50 is more than 25% slower than the reference
   (108.6 ms, Intel Xeon Platinum 8573C, Actions run 47464316825) is marked INVALID-RUNNER.
2. **Sweep and verdict in the same job:** the A47 rule picks the depth from a sweep timed in this job; the verdict
   times that depth three more times in this job. The CPU model is recorded with every result.
3. **Nothing is dropped:** an INVALID-RUNNER verdict run is kept in the report and run again once; the verdict is
   the worst VALID run. If the runner is invalid at the start, the job reports INVALID-RUNNER (exit 3) and is re-run
   once as a whole; if no valid run remains, the result is NO-VALID-RUN and the owner is asked.

``judge`` fails the measurement (exit 1) when a timing was not preceded by the settle step or when sweep and verdict
came from different jobs. An honest O1 FAIL exits 0, like every quality and latency mark (A41).
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import os
import sys
import tomllib
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from eval import metrics, oracle  # noqa: E402
from scripts import bench_env, eval_dev, tune_dev  # noqa: E402

REFERENCE = {
    "cpu_model": "INTEL(R) XEON(R) PLATINUM 8573C",
    "rerank_20_p50_ms": 108.6,
    "source": "Actions run 47464316825, dev evaluation, benchmark at the start",
}
SLOW_FACTOR = 1.25
DEPTHS = (5, 10, 15, 20, 30)
RUNS = 3
EXIT_MEASUREMENT_INVALID = 1
EXIT_INVALID_RUNNER = 3


def runner_valid(bench_p50_ms: float, reference_ms: float = REFERENCE["rerank_20_p50_ms"]) -> bool:
    return bench_p50_ms <= reference_ms * SLOW_FACTOR


def make_settle(
    vacuum: Callable[[], None],
    score: Callable[[str, Sequence[str]], Sequence[float]],
    cpu: Callable[[], dict[str, Any]] = bench_env.cpu_info,
) -> Callable[[], dict[str, Any]]:
    """The step before every timing: ``VACUUM ANALYZE``, then the fixed benchmark and the runner check."""

    def settle() -> dict[str, Any]:
        vacuum()
        bench = bench_env.rerank_benchmark(score)
        info = cpu()
        return {
            "vacuumed": True,
            "bench_p50_ms": bench["p50_ms"],
            "bench_max_ms": bench["max_ms"],
            "cpu_model": info["cpu_model"],
            "cpus": info["cpus"],
            "valid": runner_valid(bench["p50_ms"]),
        }

    return settle


def measure(
    *,
    depths: Sequence[int],
    sweep_depth: Callable[[int], dict[str, Any]],
    verdict_run: Callable[[int], dict[str, Any]],
    settle: Callable[[], dict[str, Any]],
    job: dict[str, Any],
    budget_ms: float,
    runs: int = RUNS,
) -> dict[str, Any]:
    """Sweep, choose by the A47 rule, then time the chosen depth ``runs`` times; every timing follows ``settle``."""
    start = settle()
    report: dict[str, Any] = {"job": job, "start": start, "budget_ms": budget_ms, "reference": REFERENCE}
    if not start["valid"]:
        report["status"] = "INVALID-RUNNER"
        return report
    rows = []
    for depth in depths:
        check = settle()
        rows.append({**sweep_depth(depth), "settle": check, "job": job})
    choice = tune_dev.choose(rows, budget_ms)
    timed = []
    for index in range(1, runs + 1):
        for attempt in (1, 2):  # an INVALID-RUNNER run is kept and run again once
            check = settle()
            timing = verdict_run(choice["depth"])
            status = "VALID" if check["valid"] else "INVALID-RUNNER"
            timed.append(
                {"run": index, "attempt": attempt, "depth": choice["depth"], **timing, "settle": check, "job": job}
                | {"status": status}
            )
            if status == "VALID":
                break
    report |= {"status": "MEASURED", "sweep": rows, "choice": choice, "verdict_runs": timed}
    return report


def judge(report: dict[str, Any]) -> dict[str, Any]:
    """The O1 verdict from a ``measure`` report, after checking how it was measured."""
    if report.get("status") == "INVALID-RUNNER":
        return {"result": "INVALID-RUNNER", "problems": [], "worst_valid_p95_ms": None}
    problems: list[str] = []
    timings = [("sweep depth", r) for r in report["sweep"]] + [("verdict run", r) for r in report["verdict_runs"]]
    for label, row in timings:
        settle = row.get("settle") or {}
        name = f"{label} {row.get('depth')}" + (f" #{row['run']}.{row['attempt']}" if "run" in row else "")
        if not settle.get("vacuumed"):
            problems.append(f"{name}: timed without VACUUM ANALYZE first")
        if settle.get("bench_p50_ms") is None:
            problems.append(f"{name}: timed without the benchmark check first")
        if row.get("job") != report["job"]:
            problems.append(f"{name}: measured in a different job from the verdict")
    if any(r["depth"] != report["choice"]["depth"] for r in report["verdict_runs"]):
        problems.append("a verdict run timed a depth other than the rule's choice")
    if problems:
        return {"result": "MEASUREMENT-INVALID", "problems": problems, "worst_valid_p95_ms": None}
    valid = [r for r in report["verdict_runs"] if r["status"] == "VALID"]
    if not valid:
        return {"result": "NO-VALID-RUN", "problems": [], "worst_valid_p95_ms": None}
    worst = max(valid, key=lambda r: r["p95_ms"])
    return {
        "result": "PASS" if worst["p95_ms"] <= report["budget_ms"] else "FAIL",
        "problems": [],
        "worst_valid_p95_ms": worst["p95_ms"],
        "worst_valid_run": worst["run"],
        "cpu_model": worst["settle"]["cpu_model"],
        "depth": report["choice"]["depth"],
    }


def markdown(report: dict[str, Any], verdict: dict[str, Any]) -> str:
    job, start = report["job"], report["start"]
    lines = [
        f"# O1 query latency, sweep and verdict in one job ({job.get('run_id')})",
        "",
        "> Stage 16, simulated engagement. Dev queries only. Mark unchanged (p95 <= 800 ms, worst valid run);"
        " measurement per amendment A53.",
        "",
        f"- Runner `{job.get('runner')}`: {start['cpu_model']}, {start['cpus']} CPUs; benchmark p50"
        f" {start['bench_p50_ms']} ms (reference {REFERENCE['rerank_20_p50_ms']} ms; invalid above"
        f" {REFERENCE['rerank_20_p50_ms'] * SLOW_FACTOR:.1f} ms).",
        f"- **O1: {verdict['result']}**"
        + (
            f", worst valid run p95 {verdict['worst_valid_p95_ms']} ms at depth {verdict['depth']}"
            f" on {verdict['cpu_model']}."
            if verdict.get("worst_valid_p95_ms") is not None
            else "."
        ),
    ]
    lines += [f"- Problem: {p}" for p in verdict["problems"]]
    if report.get("status") != "MEASURED":
        return "\n".join(lines) + "\n"
    lines += [
        "",
        "## Sweep (A47 rule)",
        "",
        "| Depth | Recall@5 | MRR@10 | p50 / p95 ms (worst run) | Benchmark before (ms) | Missed |",
        "|---|---|---|---|---|---|",
    ]
    for r in report["sweep"]:
        lines.append(
            f"| {r['depth']} | {r['recall_at_5']:.3f} | {r['mrr_at_10']:.3f} |"
            f" {r['worst_p50_ms']} / {r['worst_p95_ms']} | {r['settle']['bench_p50_ms']} |"
            f" {', '.join(r.get('missed', []))} |"
        )
    lines += [
        "",
        f"Rule's choice: **depth {report['choice']['depth']}**.",
        "",
        "## Verdict runs",
        "",
        "| Run | Attempt | Depth | p50 / p95 ms | Benchmark before (ms) | CPU | Status |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in report["verdict_runs"]:
        s = r["settle"]
        lines.append(
            f"| {r['run']} | {r['attempt']} | {r['depth']} | {r['p50_ms']} / {r['p95_ms']} | {s['bench_p50_ms']} |"
            f" {s['cpu_model']} | {r['status']} |"
        )
    return "\n".join(lines) + "\n"


def exit_code(verdict: dict[str, Any]) -> int:
    if verdict["result"] == "MEASUREMENT-INVALID":
        return EXIT_MEASUREMENT_INVALID
    if verdict["result"] == "INVALID-RUNNER":
        return EXIT_INVALID_RUNNER
    return 0


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - needs Postgres and the real models (CI)
    from eval.vector_cache import CachedEmbedder
    from kplatform import config, models
    from kplatform.access import Principal
    from kplatform.search import Searcher
    from kplatform.store import PgStore, is_local_dsn

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=ROOT / "results" / "o1")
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
    store = PgStore(dsn)
    job = {
        "run_id": os.environ.get("GITHUB_RUN_ID", "local"),
        "attempt": os.environ.get("GITHUB_RUN_ATTEMPT", "1"),
        "job": os.environ.get("GITHUB_JOB", "local"),
        "runner": os.environ.get("RUNNER_NAME", "local"),
    }

    settle = make_settle(store.vacuum_analyze, reranker.score)

    def searcher_at(depth: int) -> Searcher:
        return Searcher(store, embedder, reranker, dataclasses.replace(cfg.search, rerank_depth=depth))

    def timed_runs(depth: int, runs: int) -> list[eval_dev.Run]:
        s = searcher_at(depth)

        def search(q: metrics.Query) -> tuple[Any, ...]:
            result = s.search(q.text, Principal(q.tenant, q.property, q.role), mode="hybrid", k=eval_dev.DEPTH)
            return eval_dev.platform_hits(result, catalog), result.removed_by_post_check, result.timings_ms

        return eval_dev.collect(search, queries, runs, s.clear_caches)

    problems: list[str] = []

    def sweep_depth(depth: int) -> dict[str, Any]:
        summary = eval_dev.summarise({"P": timed_runs(depth, RUNS)}, queries, catalog, pii, injections, marks)
        safety = summary["systems"]["P"]["safety"]
        if any(v["count"] for v in safety.values()):
            problems.append(f"depth {depth}: safety events {safety}")
        return tune_dev.row_for(depth, summary)

    def verdict_run(depth: int) -> dict[str, Any]:
        run = timed_runs(depth, 1)[0]
        values = sorted(run.latency_ms.values())
        return {
            "p50_ms": round(eval_dev.nearest_rank(values, 0.50), 1),
            "p95_ms": round(eval_dev.nearest_rank(values, 0.95), 1),
        }

    try:
        store.embed_pending(embedder)
        report = measure(
            depths=DEPTHS,
            sweep_depth=sweep_depth,
            verdict_run=verdict_run,
            settle=settle,
            job=job,
            budget_ms=budget,
        )
    finally:
        store.close()
        embedder.close()

    verdict = judge(report)
    report |= {
        "commit": os.environ.get("GITHUB_SHA", "local"),
        "config_sha256": config.digest(),
        "config_rerank_depth": cfg.search.rerank_depth,
        "verdict": verdict,
        "safety_problems": problems,
    }
    target = args.out / f"o1-{job['run_id']}-{job['attempt']}"
    target.mkdir(parents=True, exist_ok=True)
    (target / "o1.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    (target / "o1.md").write_text(markdown(report, verdict), encoding="utf-8", newline="\n")
    print(markdown(report, verdict))
    if report.get("choice") and report["choice"]["depth"] != cfg.search.rerank_depth:
        print(
            f"NOTE  the rule chose depth {report['choice']['depth']}; config/platform.toml has"
            f" {cfg.search.rerank_depth}: the configuration must follow the rule before it is frozen"
        )
    for problem in problems + verdict["problems"]:
        print(f"FAIL  {problem}", file=sys.stderr)
    return 1 if problems else exit_code(verdict)


if __name__ == "__main__":
    raise SystemExit(main())
