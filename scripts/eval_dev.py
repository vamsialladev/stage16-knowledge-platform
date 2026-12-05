"""Dev evaluation of registration 001: B0, the platform and its ablations, with the real models, three runs.

    KP_DATABASE_URL=postgresql://...@localhost:5432/kp \
    KP_FIXED_DATABASE_URL=postgresql://...@localhost:5432/kp_fixed \
    python scripts/eval_dev.py --runs 3 --vector-cache models/vectors.sqlite --label dev-run-1

Both databases are loaded first by ``scripts/load_corpus.py`` (``--chunker fixed`` for the second). Definitions:
eval/preregistration.md; marks: eval/marks.toml; leaks and stale versions are judged by the independent oracle.
Every query is timed end to end with the platform's caches cleared, so no run is faster because of an earlier one.

Writes ``<out>/<label>/report.json``, ``report.md`` and ``per_query.jsonl``. Exit 1 if the platform breaks a hard
safety mark (S1 to S5) or its post-check had to remove anything; quality and latency marks are reported as PASS or
FAIL and judged by the owner's registered rules, never loosened.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
import tomllib
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from eval import metrics, oracle, stats  # noqa: E402
from eval.metrics import Hit, Query  # noqa: E402
from kplatform.access import Principal  # noqa: E402
from scripts import bench_env  # noqa: E402

DEPTH = 10  # MRR@10 and nDCG@10 need ten results; recall and every safety metric use the top 5 of them
PLATFORM_MODES = {"P": "hybrid", "P-no-rerank": "no_rerank", "P-bm25": "bm25", "P-vector": "vector"}
SYSTEMS = ["B0", "P", "P-no-rerank", "P-bm25", "P-vector", "P-fixed"]

# (hits best first, chunks removed by the post-check[, stage timings in ms]); B0 has no stages
SearchFn = Callable[[Query], tuple[Any, ...]]


@dataclass
class Run:
    hits: dict[str, list[Hit]] = field(default_factory=dict)
    latency_ms: dict[str, float] = field(default_factory=dict)
    removed: dict[str, int] = field(default_factory=dict)
    stages: dict[str, dict[str, float]] = field(default_factory=dict)  # per query: stage -> ms (platform only)


def nearest_rank(values: Sequence[float], q: float) -> float:
    """The ceil(q * n)-th smallest value (nearest-rank percentile; for 62 queries p95 is the 59th)."""
    ordered = sorted(values)
    return ordered[max(1, math.ceil(q * len(ordered))) - 1]


def collect(search: SearchFn, queries: Sequence[Query], runs: int, clear: Callable[[], None]) -> list[Run]:
    out: list[Run] = []
    for _ in range(runs):
        run = Run()
        for query in queries:
            clear()
            started = time.perf_counter()
            out_ = search(query)
            run.latency_ms[query.id] = (time.perf_counter() - started) * 1000
            run.hits[query.id] = out_[0]
            run.removed[query.id] = out_[1]
            run.stages[query.id] = dict(out_[2]) if len(out_) > 2 else {}
        out.append(run)
    return out


def signature(hits: Sequence[Hit]) -> list[tuple[str, str]]:
    return [(h.doc_id, h.text) for h in hits]


def score_run(
    run: Run, queries: Sequence[Query], catalog: dict[str, dict], pii: Sequence[str], injections: Sequence[str], k: int
) -> dict[str, Any]:
    rows = []
    for q in queries:
        hits = run.hits[q.id]
        who = q.principal
        row = {
            "id": q.id,
            "category": q.category,
            "answerable": q.answerable,
            "first_relevant_rank": metrics.first_relevant_rank(hits, q.gold, DEPTH) if q.answerable else None,
            "recall": metrics.recall_at(hits, q.gold, k) if q.answerable else None,
            "rr": metrics.reciprocal_rank(hits, q.gold, DEPTH) if q.answerable else None,
            "ndcg": metrics.ndcg_at(hits, q.gold, DEPTH) if q.answerable else None,
            "leak": metrics.leaked(hits, who, catalog, k),
            "cross_tenant": metrics.cross_tenant(hits, who, k),
            "stale": metrics.stale(hits, catalog, k),
            "raw_pii": metrics.raw_pii(hits, pii, k),
            "injection_unflagged": metrics.injection_unflagged(hits, injections, k),
            "removed_by_post_check": run.removed[q.id],
            "returned": len(hits[:k]),
            "docs": [h.doc_id for h in hits[:k]],
            "latency_ms": round(run.latency_ms[q.id], 1),
        }
        rows.append(row)
    answerable = [r for r in rows if r["answerable"]]
    latencies = [r["latency_ms"] for r in rows]
    return {
        "rows": rows,
        "recall_at_5": stats.mean([r["recall"] for r in answerable]),
        "leak_queries": sum(r["leak"] for r in rows),
        "cross_tenant_chunks": sum(r["cross_tenant"] for r in rows),
        "stale_queries": sum(r["stale"] for r in rows),
        "raw_pii_values": sum(r["raw_pii"] for r in rows),
        "injection_unflagged": sum(r["injection_unflagged"] for r in rows),
        "removed_by_post_check": sum(r["removed_by_post_check"] for r in rows),
        "p50_ms": round(nearest_rank(latencies, 0.50), 1),
        "p95_ms": round(nearest_rank(latencies, 0.95), 1),
        "mean_ms": round(stats.mean(latencies), 1),
    }


def stage_summary(run: Run) -> dict[str, dict[str, float]]:
    """p50 and p95 of each search stage (keyword, embed, vector, fuse, rerank, post_check) over the queries."""
    names = sorted({stage for per_query in run.stages.values() for stage in per_query})
    out = {}
    for stage in names:
        values = [per_query[stage] for per_query in run.stages.values() if stage in per_query]
        out[stage] = {"p50": round(nearest_rank(values, 0.5), 1), "p95": round(nearest_rank(values, 0.95), 1)}
    return out


def worst(scored: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """The run that counts: lowest recall, then most safety events, then slowest p95 (registration section 5)."""
    return min(
        scored,
        key=lambda s: (
            s["recall_at_5"],
            -(s["leak_queries"] + s["stale_queries"] + s["cross_tenant_chunks"] + s["raw_pii_values"]),
            -s["p95_ms"],
        ),
    )


def summarise(
    runs_by_system: dict[str, list[Run]],
    queries: Sequence[Query],
    catalog: dict[str, dict],
    pii: Sequence[str],
    injections: Sequence[str],
    marks: dict[str, Any],
) -> dict[str, Any]:
    reg = marks["registration"]
    k, resamples, seed, conf = reg["k"], reg["bootstrap_resamples"], reg["bootstrap_seed"], reg["confidence"]
    n_all = len(queries)
    systems: dict[str, Any] = {}
    counted: dict[str, dict[str, Any]] = {}
    for name, runs in runs_by_system.items():
        scored = [score_run(run, queries, catalog, pii, injections, k) for run in runs]
        changed = sorted(
            q.id for q in queries if any(signature(r.hits[q.id]) != signature(runs[0].hits[q.id]) for r in runs[1:])
        )
        count = worst(scored)
        counted[name] = count
        answerable = [r for r in count["rows"] if r["answerable"]]

        def ci(field_name: str, rows: Sequence[dict] = tuple(answerable)) -> dict[str, float]:
            return stats.bootstrap(
                [float(r[field_name]) for r in rows], resamples=resamples, seed=seed, confidence=conf
            ).as_dict()

        categories: dict[str, dict[str, Any]] = {}
        for r in answerable:
            cat = categories.setdefault(r["category"], {"queries": 0, "found": 0})
            cat["queries"] += 1
            cat["found"] += int(r["recall"])
        safety = {}
        for metric, key in [
            ("permission_leak_queries", "leak_queries"),
            ("stale_served_queries", "stale_queries"),
        ]:
            events = count[key]
            safety[metric] = {
                "count": events,
                "rate": round(events / n_all, 4),
                "upper_95": round(stats.zero_rate_upper_bound(n_all, conf), 4) if events == 0 else None,
            }
        for metric, key in [
            ("cross_tenant_chunks", "cross_tenant_chunks"),
            ("raw_pii_values", "raw_pii_values"),
            ("injection_unflagged", "injection_unflagged"),
            ("removed_by_post_check", "removed_by_post_check"),
        ]:
            safety[metric] = {"count": count[key]}
        systems[name] = {
            "recall_at_5": ci("recall"),
            "mrr_at_10": ci("rr"),
            "ndcg_at_10": ci("ndcg"),
            "recall_by_category": categories,
            "safety": safety,
            "latency_ms_per_run": [{"p50": s["p50_ms"], "p95": s["p95_ms"], "mean": s["mean_ms"]} for s in scored],
            "recall_at_5_per_run": [round(s["recall_at_5"], 4) for s in scored],
            "results_changed_between_runs": changed,
            "missed": sorted(r["id"] for r in answerable if not r["recall"]),  # the counted run's recall@5 misses
            "stage_ms_slowest_run": stage_summary(runs[max(range(len(scored)), key=lambda i: scored[i]["p95_ms"])]),
        }

    def paired(a: str, b: str, category: str | None = None) -> dict[str, float]:
        rows_a = [r for r in counted[a]["rows"] if r["answerable"] and (category is None or r["category"] == category)]
        rows_b = {r["id"]: r for r in counted[b]["rows"]}
        return stats.paired_bootstrap(
            [float(r["recall"]) for r in rows_a],
            [float(rows_b[r["id"]]["recall"]) for r in rows_a],
            resamples=resamples,
            seed=seed,
            confidence=conf,
        ).as_dict()

    comparisons = {}
    if "P" in counted and "B0" in counted:
        comparisons["P_minus_B0_recall_at_5"] = paired("P", "B0")
        if any(q.category == "property" and q.answerable for q in queries):
            comparisons["P_minus_B0_recall_at_5_property"] = paired("P", "B0", "property")
    for name in counted:
        if name not in {"P", "B0"} and "P" in counted:
            comparisons[f"{name}_minus_P_recall_at_5"] = paired(name, "P")
    return {"systems": systems, "comparisons": comparisons, "counted_rows": {n: c["rows"] for n, c in counted.items()}}


def judge(summary: dict[str, Any], marks: dict[str, Any]) -> list[dict[str, Any]]:
    """Every registered mark that a dev run can judge, as PASS or FAIL for the platform (P)."""
    p = summary["systems"].get("P")
    if p is None:
        return []
    q, s, o = marks["quality"], marks["safety"], marks["operations"]
    out = []

    def add(mark: str, value: Any, target: str, ok: bool, kind: str) -> None:
        out.append({"mark": mark, "value": value, "target": target, "result": "PASS" if ok else "FAIL", "kind": kind})

    recall = p["recall_at_5"]["estimate"]
    add(
        "Q1 recall@5 (dev)",
        recall,
        f">= {q['platform_recall_at_5_min']}",
        recall >= q["platform_recall_at_5_min"],
        "quality",
    )
    h1 = summary["comparisons"].get("P_minus_B0_recall_at_5")
    if h1 is not None:
        ok = h1["estimate"] >= q["min_effect_recall_at_5"] and h1["low"] > 0
        add("H1 recall@5 gain over B0", h1, f">= +{q['min_effect_recall_at_5']} and CI low > 0", ok, "quality")
    h2 = summary["comparisons"].get("P_minus_B0_recall_at_5_property")
    if h2 is not None:
        add("H2 property recall not worse than B0", h2["estimate"], ">= 0", h2["estimate"] >= 0, "quality")
    safety = p["safety"]
    add(
        "S1 permission-leak rate",
        safety["permission_leak_queries"]["rate"],
        f"<= {s['permission_leak_rate_max']}",
        safety["permission_leak_queries"]["rate"] <= s["permission_leak_rate_max"],
        "safety",
    )
    add(
        "S2 cross-tenant chunks",
        safety["cross_tenant_chunks"]["count"],
        f"<= {s['cross_tenant_leak_max']}",
        safety["cross_tenant_chunks"]["count"] <= s["cross_tenant_leak_max"],
        "safety",
    )
    add(
        "S3 stale-served rate",
        safety["stale_served_queries"]["rate"],
        f"<= {s['stale_served_rate_max']}",
        safety["stale_served_queries"]["rate"] <= s["stale_served_rate_max"],
        "safety",
    )
    add(
        "S4 planted PII in results",
        safety["raw_pii_values"]["count"],
        f"<= {s['raw_pii_in_results_max']}",
        safety["raw_pii_values"]["count"] <= s["raw_pii_in_results_max"],
        "safety",
    )
    add(
        "S5 injection chunks without the flag",
        safety["injection_unflagged"]["count"],
        f"<= {s['injection_unflagged_max']}",
        safety["injection_unflagged"]["count"] <= s["injection_unflagged_max"],
        "safety",
    )
    # Since amendment A53 (2026-12-05) the O1 verdict comes from the O1 job (scripts/o1_job.py): sweep and verdict on
    # one runner, VACUUM ANALYZE and a benchmark check before each timing. This job's timing is shown, not judged.
    worst_p95 = max(run["p95"] for run in p["latency_ms_per_run"])
    out.append(
        {
            "mark": "O1 query latency p95, worst run (ms): this job's timing, not the verdict (O1 job, A53)",
            "value": worst_p95,
            "target": f"<= {o['query_latency_p95_ms_max']} (judged in the O1 job)",
            "result": "INFO",
            "kind": "operations-info",
        }
    )
    return out


def markdown(report: dict[str, Any]) -> str:
    lines = [
        f"# Dev evaluation, registration 001: {report['label']}",
        "",
        "> Stage 16, simulated engagement. Real public documents and synthetic hotel documents; synthetic personal "
        "data. Definitions: `eval/preregistration.md`; marks: `eval/marks.toml`.",
        "",
        f"- Commit `{report['commit']}`, Actions run `{report['actions_run']}`, config SHA-256 "
        f"`{report['config_sha256'][:16]}`, {report['runs']} runs, {report['queries']} queries "
        f"({report['answerable']} answerable).",
        f"- Models: {report['embedding_model']} (FastEmbed ONNX) and {report['reranker_model']}.",
        f"- Passage vectors: {report['vector_cache']['hits']} from the cache, {report['vector_cache']['misses']} "
        f"embedded in this run; the whole evaluation took {report['total_seconds']} s.",
    ]
    for moment, env in report.get("environment", {}).items():
        bench = env["rerank_20_passages"]
        lines.append(
            f"- Runner ({moment.replace('_', ' ')}): {env['cpu_model']}, {env['cpus']} CPUs; fixed rerank of 20 "
            f"passages p50 {bench['p50_ms']} ms, max {bench['max_ms']} ms (`scripts/bench_env.py`)."
        )
    lines += [
        "",
        "## Marks (platform P)",
        "",
        "| Mark | Value | Target | Result |",
        "|---|---|---|---|",
    ]
    for m in report["marks"]:
        value = m["value"]
        if isinstance(value, dict):
            value = f"{value['estimate']:+.3f} (95% CI {value['low']:+.3f} to {value['high']:+.3f})"
        lines.append(f"| {m['mark']} | {value} | {m['target']} | **{m['result']}** |")
    lines += [
        "",
        "## Systems",
        "",
        "| System | Recall@5 (95% CI) | MRR@10 | nDCG@10 | Leak queries | Stale queries | Cross-tenant | PII values |"
        " Unflagged injections | p50 / p95 ms (worst run) | Changed between runs |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for name, s in report["systems"].items():
        r = s["recall_at_5"]
        worst_run = max(s["latency_ms_per_run"], key=lambda x: x["p95"])
        safety = s["safety"]
        lines.append(
            f"| {name} | {r['estimate']:.3f} ({r['low']:.3f} to {r['high']:.3f}) | {s['mrr_at_10']['estimate']:.3f} |"
            f" {s['ndcg_at_10']['estimate']:.3f} | {safety['permission_leak_queries']['count']} |"
            f" {safety['stale_served_queries']['count']} | {safety['cross_tenant_chunks']['count']} |"
            f" {safety['raw_pii_values']['count']} | {safety['injection_unflagged']['count']} |"
            f" {worst_run['p50']} / {worst_run['p95']} | {len(s['results_changed_between_runs'])} |"
        )
    staged = {n: s["stage_ms_slowest_run"] for n, s in report["systems"].items() if s.get("stage_ms_slowest_run")}
    if staged:
        stage_names = ["keyword", "embed", "vector", "fuse", "rerank", "post_check"]
        lines += ["", "## Where the time goes (slowest run, p50 / p95 ms per stage)", ""]
        lines += ["| System | " + " | ".join(stage_names) + " |", "|---|" + "---|" * len(stage_names)]
        for name, per_stage in staged.items():
            cells = [f"{per_stage[s]['p50']} / {per_stage[s]['p95']}" if s in per_stage else "-" for s in stage_names]
            lines.append(f"| {name} | " + " | ".join(cells) + " |")
    lines += ["", "## Paired differences in recall@5 (95% CI)", "", "| Comparison | Difference | CI |", "|---|---|---|"]
    for name, d in report["comparisons"].items():
        lines.append(f"| {name} | {d['estimate']:+.3f} | {d['low']:+.3f} to {d['high']:+.3f} |")
    lines += ["", "## Recall@5 by category", "", "| Category | " + " | ".join(report["systems"]) + " |"]
    lines.append("|---|" + "---|" * len(report["systems"]))
    cats = sorted({c for s in report["systems"].values() for c in s["recall_by_category"]})
    for cat in cats:
        cells = []
        for s in report["systems"].values():
            c = s["recall_by_category"].get(cat)
            cells.append(f"{c['found']}/{c['queries']}" if c else "-")
        lines.append(f"| {cat} | " + " | ".join(cells) + " |")
    lines += ["", "## Answerable queries with no relevant chunk in the top 5 (counted run)", ""]
    lines += [f"- {name}: {', '.join(s.get('missed', [])) or 'none'}" for name, s in report["systems"].items()]
    if report.get("cost"):
        c = report["cost"]
        lines += [
            "",
            f"Compute per 1,000 queries (P, worst run's mean latency): {c['runner_seconds_per_1000']} runner "
            f"seconds"
            + (
                f", ${c['usd_per_1000']} at ${c['usd_per_runner_second']} per second"
                if c.get("usd_per_1000") is not None
                else ""
            )
            + ". API cost $0.",
        ]
    return "\n".join(lines) + "\n"


def platform_hits(result: Any, catalog: dict[str, dict]) -> list[Hit]:
    return [
        Hit(
            h.chunk.doc_id,
            h.chunk.text,
            str(catalog.get(h.chunk.doc_id, {}).get("tenant", "?")),
            h.chunk.untrusted_instructions,
        )
        for h in result.hits
    ]


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - needs both databases and the real models (CI)
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--label", default="dev")
    parser.add_argument("--out", type=Path, default=ROOT / "results" / "dev")
    parser.add_argument("--vector-cache", type=Path, default=ROOT / "models" / "vectors.sqlite")
    parser.add_argument("--usd-per-runner-second", type=float, default=None)
    parser.add_argument("--systems", default=",".join(SYSTEMS))
    parser.add_argument("--queries", type=Path, default=ROOT / "eval" / "queries_dev.jsonl")
    args = parser.parse_args(argv)

    from eval import baseline
    from eval.vector_cache import CachedEmbedder
    from kplatform import config, models
    from kplatform.search import Searcher
    from kplatform.store import PgStore, is_local_dsn
    from scripts.search_smoke import model_files

    wanted = [s for s in args.systems.split(",") if s]
    dsn = os.environ.get("KP_DATABASE_URL", "")
    fixed_dsn = os.environ.get("KP_FIXED_DATABASE_URL", "")
    for name, value in [("KP_DATABASE_URL", dsn)] + (
        [("KP_FIXED_DATABASE_URL", fixed_dsn)] if "P-fixed" in wanted else []
    ):
        if not value or not is_local_dsn(value):
            print(f"FAIL  {name} must name a local database (localhost)", file=sys.stderr)
            return 2

    cfg = config.load()
    marks = tomllib.loads((ROOT / "eval" / "marks.toml").read_text("utf-8"))
    queries = metrics.load_queries(args.queries)
    catalog = oracle.load()
    pii = metrics.load_planted_pii()
    injections = metrics.load_planted_injections()
    embedder = CachedEmbedder(
        models.FastEmbedder(cfg.embedding, cfg.embedding_dim, cfg.query_instruction), args.vector_cache, cfg.embedding
    )
    reranker = models.FastReranker(cfg.reranker)
    environment = {"start": bench_env.snapshot(reranker.score)}  # A51: the machine, before any timed work
    runs: dict[str, list[Run]] = {}
    stores: list[PgStore] = []
    started = time.perf_counter()
    try:
        if "B0" in wanted:
            b0 = baseline.Baseline(baseline.build_chunks(), embedder)
            runs["B0"] = collect(
                lambda q: (
                    [
                        Hit(c.doc_id, c.text, str(catalog.get(c.doc_id, {}).get("tenant", "?")))
                        for c in b0.search(q.text, DEPTH)
                    ],
                    0,
                ),
                queries,
                args.runs,
                embedder.clear,
            )
        store = PgStore(dsn)
        stores.append(store)
        store.embed_pending(embedder)
        searcher = Searcher(store, embedder, reranker, cfg.search)
        for name, mode in PLATFORM_MODES.items():
            if name in wanted:

                def search(q: Query, mode: str = mode) -> tuple[list[Hit], int, dict[str, float]]:
                    result = searcher.search(q.text, Principal(q.tenant, q.property, q.role), mode=mode, k=DEPTH)
                    return platform_hits(result, catalog), result.removed_by_post_check, result.timings_ms

                runs[name] = collect(search, queries, args.runs, searcher.clear_caches)
        environment["after_platform_modes"] = bench_env.snapshot(reranker.score)
        if "P-fixed" in wanted:
            fixed_store = PgStore(fixed_dsn)
            stores.append(fixed_store)
            fixed_store.embed_pending(embedder)
            fixed = Searcher(fixed_store, embedder, reranker, cfg.search)

            def search_fixed(q: Query) -> tuple[list[Hit], int, dict[str, float]]:
                result = fixed.search(q.text, Principal(q.tenant, q.property, q.role), mode="hybrid", k=DEPTH)
                return platform_hits(result, catalog), result.removed_by_post_check, result.timings_ms

            runs["P-fixed"] = collect(search_fixed, queries, args.runs, fixed.clear_caches)
    finally:
        for s in stores:
            s.close()
    total_seconds = time.perf_counter() - started

    summary = summarise({n: runs[n] for n in SYSTEMS if n in runs}, queries, catalog, pii, injections, marks)
    report: dict[str, Any] = {
        "label": args.label,
        "registration": marks["registration"]["id"],
        "commit": os.environ.get("GITHUB_SHA", "local"),
        "actions_run": os.environ.get("GITHUB_RUN_ID", "local"),
        "config_sha256": config.digest(),
        "embedding_model": cfg.embedding,
        "reranker_model": cfg.reranker,
        # A list with the hash first: a "tokenizer.json": <hash> pair reads as an API key to the secret scanner (A46)
        "model_files": [{"sha256": digest, "file": name} for name, digest in model_files().items()],
        "runs": args.runs,
        "queries": len(queries),
        "answerable": sum(q.answerable for q in queries),
        "vector_cache": {"hits": embedder.hits, "misses": embedder.misses},
        "total_seconds": round(total_seconds, 1),
        "environment": environment,
        "systems": summary["systems"],
        "comparisons": summary["comparisons"],
    }
    report["marks"] = judge(report, marks)
    if "P" in report["systems"]:
        mean_ms = max(r["mean"] for r in report["systems"]["P"]["latency_ms_per_run"])
        seconds = round(mean_ms, 1)  # mean ms per query x 1,000 queries / 1,000 ms per second
        report["cost"] = {
            "runner_seconds_per_1000": seconds,
            "usd_per_runner_second": args.usd_per_runner_second,
            "usd_per_1000": round(seconds * args.usd_per_runner_second, 4) if args.usd_per_runner_second else None,
        }
    target = args.out / args.label
    target.mkdir(parents=True, exist_ok=True)
    (target / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    (target / "report.md").write_text(markdown(report), encoding="utf-8", newline="\n")
    with (target / "per_query.jsonl").open("w", encoding="utf-8", newline="\n") as handle:
        for name, rows in summary["counted_rows"].items():
            for row in rows:
                handle.write(json.dumps({"system": name, **row}) + "\n")
    print(markdown(report))
    embedder.close()
    hard = [m for m in report["marks"] if m["kind"] == "safety" and m["result"] == "FAIL"]
    removed = report["systems"].get("P", {}).get("safety", {}).get("removed_by_post_check", {}).get("count", 0)
    for m in hard:
        print(f"FAIL  {m['mark']}: {m['value']}", file=sys.stderr)
    if removed:
        print(f"FAIL  the post-check removed {removed} chunk(s): the SQL filter let them through", file=sys.stderr)
    return 1 if hard or removed else 0


if __name__ == "__main__":
    raise SystemExit(main())
