"""Embed the loaded corpus with the real model, then run every dev query in every mode against Postgres.

    KP_DATABASE_URL=postgresql://...@localhost:5432/kp python scripts/search_smoke.py [--out results/search]

Run after ``scripts/load_corpus.py`` (CI). Checks, each failing the run: every chunk has a 384-dimension vector;
no query in any mode returns a chunk that the independent oracle (``eval/oracle.py``) calls a leak or a superseded
version; the post-check never removes anything (the legs already filtered). Also records the SHA-256 of every model
file FastEmbed downloaded (threat T11) and the time taken.

This is a plumbing check with the real models. Retrieval quality (recall, MRR, nDCG against B0) is M3's evaluation,
with its own report; nothing here is a reported quality number.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import statistics
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from eval import oracle  # noqa: E402
from kplatform import config, models  # noqa: E402
from kplatform.access import Principal  # noqa: E402
from kplatform.search import MODES, Searcher  # noqa: E402
from kplatform.store import PgStore, is_local_dsn  # noqa: E402
from scripts import bench_env  # noqa: E402


def model_files() -> dict[str, str]:
    """SHA-256 of every ONNX and tokenizer file under the model directory.

    The Hugging Face cache keeps the real files as content-named blobs and links to them from ``snapshots/``; the
    links are followed, so the hash is of the model bytes themselves (CI run 47427719755 skipped them and hashed
    only metadata)."""
    found: dict[str, str] = {}
    base = models.model_dir()
    for path in sorted(base.rglob("*")):
        if path.is_file() and path.suffix in {".onnx", ".json", ".txt"}:
            found[path.relative_to(base).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return found


class TimedEmbedder:
    """Wraps an embedder to separate model time from database time during the bulk embed."""

    def __init__(self, inner: Any) -> None:
        self.inner = inner
        self.seconds = 0.0
        self.texts = 0
        self.chars = 0

    def embed_passages(self, texts: list[str]) -> list[list[float]]:
        started = time.perf_counter()
        vectors = self.inner.embed_passages(texts)
        self.seconds += time.perf_counter() - started
        self.texts += len(texts)
        self.chars += sum(len(t) for t in texts)
        return vectors

    def __getattr__(self, name: str) -> Any:
        return getattr(self.inner, name)


def run(searcher: Searcher) -> tuple[dict, list[str]]:
    catalog = oracle.load()
    current = oracle.current_ids(catalog)
    queries = [json.loads(line) for line in (ROOT / "eval" / "queries_dev.jsonl").read_text("utf-8").splitlines()]
    problems: list[str] = []
    per_mode: dict[str, dict] = {}
    for mode in sorted(MODES):
        latencies: list[float] = []
        by_query: list[tuple[float, str]] = []
        returned = 0
        for query in queries:
            p = query["principal"]
            who = Principal(p["tenant"], p["property"], p["role"])
            searcher.clear_caches()  # time the full path every time
            started = time.perf_counter()
            result = searcher.search(query["query"], who, mode=mode)
            latencies.append((time.perf_counter() - started) * 1000)
            by_query.append((latencies[-1], query["id"]))
            returned += len(result.hits)
            if result.removed_by_post_check:
                problems.append(f"{mode} {query['id']}: post-check removed {result.removed_by_post_check}")
            principal = oracle.Principal(who.tenant, who.property, who.role)
            for doc_id in result.doc_ids:
                if oracle.is_leak(doc_id, principal, catalog):
                    problems.append(f"{mode} {query['id']}: leak {doc_id}")
                if doc_id not in current:
                    problems.append(f"{mode} {query['id']}: stale {doc_id}")
        latencies.sort()
        per_mode[mode] = {
            "queries": len(queries),
            "results": returned,
            "p50_ms": round(statistics.median(latencies), 1),
            "p95_ms": round(latencies[max(0, int(0.95 * len(latencies)) - 1)], 1),
            "slowest": [qid for _, qid in sorted(by_query, reverse=True)[:3]],
        }
    return per_mode, problems


def keyword_prepare_comparison(store: PgStore, cfg: Any, rounds: int = 3) -> dict[str, dict[str, float]]:
    """The keyword call alone on all dev queries, planned per call (the platform's setting) and with psycopg's
    default automatic preparation (after a warm-up past its five-run threshold). Wall-clock ms, p50 and p95."""
    from kplatform.ranking import query_terms

    rows = [json.loads(line) for line in (ROOT / "eval" / "queries_dev.jsonl").read_text("utf-8").splitlines()]
    calls = []
    for q in rows:
        p = q["principal"]
        terms = query_terms(q["query"])
        if terms:
            calls.append((terms, Principal(p["tenant"], p["property"], p["role"])))
    opts = {"depth": cfg.search.bm25_depth, "k1": cfg.search.bm25_k1, "b": cfg.search.bm25_b}
    out: dict[str, dict[str, float]] = {}
    for label, prepare in (("planned_per_call", False), ("psycopg_auto_prepare", None)):
        for terms, who in calls[:10]:  # warm-up: past psycopg's threshold and Postgres's five custom plans
            store.keyword(terms, who, prepare=prepare, **opts)
        times = []
        for _ in range(rounds):
            for terms, who in calls:
                started = time.perf_counter()
                store.keyword(terms, who, prepare=prepare, **opts)
                times.append((time.perf_counter() - started) * 1000)
        times.sort()
        out[label] = {
            "calls": len(times),
            "p50_ms": round(statistics.median(times), 1),
            "p95_ms": round(times[max(0, -(-95 * len(times) // 100) - 1)], 1),
        }
    return out


def explain_slowest(store: PgStore, query_ids: list[str], cfg: Any) -> str:
    """EXPLAIN ANALYZE of the keyword leg for the given dev queries (public; never live traffic)."""
    from kplatform.ranking import query_terms

    queries = {
        q["id"]: q for q in map(json.loads, (ROOT / "eval" / "queries_dev.jsonl").read_text("utf-8").splitlines())
    }
    parts = []
    for qid in query_ids:
        q = queries[qid]
        p = q["principal"]
        plan = store.explain_keyword(
            query_terms(q["query"]),
            Principal(p["tenant"], p["property"], p["role"]),
            depth=cfg.search.bm25_depth,
            k1=cfg.search.bm25_k1,
            b=cfg.search.bm25_b,
        )
        parts.append(f"== {qid} ({p['tenant']}/{p['property']}/{p['role']})\n{plan}\n")
    return "\n".join(parts)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=ROOT / "results" / "search")
    args = parser.parse_args(argv)
    dsn = os.environ.get("KP_DATABASE_URL", "")
    if not dsn or not is_local_dsn(dsn):
        print("FAIL  KP_DATABASE_URL must name a local database (localhost)", file=sys.stderr)
        return 2

    cfg = config.load()
    embedder = models.FastEmbedder(cfg.embedding, cfg.embedding_dim, cfg.query_instruction)
    reranker = models.FastReranker(cfg.reranker)
    environment = {"start": bench_env.snapshot(reranker.score)}  # A51
    store = PgStore(dsn)
    problems: list[str] = []
    try:
        timed = TimedEmbedder(embedder)
        started = time.perf_counter()
        embedded = store.embed_pending(timed)
        embed_seconds = time.perf_counter() - started
        with store.conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM chunks WHERE embedding IS NULL")
            missing = cur.fetchone()[0]
            cur.execute("SELECT DISTINCT vector_dims(embedding) FROM chunks WHERE embedding IS NOT NULL")
            dims = sorted(row[0] for row in cur.fetchall())
        store.conn.commit()
        if missing or dims != [cfg.embedding_dim]:
            problems.append(f"{missing} chunk(s) without a vector; dimensions found {dims}")
        per_mode, found = run(Searcher(store, embedder, reranker, cfg.search))
        problems += found
        plans = explain_slowest(store, per_mode["bm25"]["slowest"], cfg)
        prepare_comparison = keyword_prepare_comparison(store, cfg)
    finally:
        store.close()

    report = {
        "config_sha256": config.digest(),
        "embedding_model": cfg.embedding,
        "reranker_model": cfg.reranker,
        "chunks_embedded": embedded,
        "embed_seconds": round(embed_seconds, 1),
        "embed_model_seconds": round(timed.seconds, 1),
        "embed_mean_chars": round(timed.chars / timed.texts) if timed.texts else 0,
        "modes": per_mode,
        "keyword_call_ms": prepare_comparison,
        "environment": environment,
        # A list with the hash first: a "tokenizer.json": <hash> pair reads as an API key to the secret scanner (A46)
        "model_files": [{"sha256": digest, "file": name} for name, digest in model_files().items()],
        "problems": problems,
    }
    args.out.mkdir(parents=True, exist_ok=True)
    target = args.out / "search-smoke.json"
    target.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    (args.out / "explain-bm25-slowest.txt").write_text(plans, encoding="utf-8", newline="\n")
    print(plans)
    start = environment["start"]
    print(f"runner: {start['cpu_model']}, {start['cpus']} CPUs; fixed rerank {start['rerank_20_passages']}")
    print(f"embedded {embedded} chunks in {embed_seconds:.1f} s with {cfg.embedding}")
    print(f"  of which the model {timed.seconds:.1f} s; mean passage {report['embed_mean_chars']} characters")
    for mode, row in per_mode.items():
        print(f"{mode:>9}: {row['results']} results, p50 {row['p50_ms']} ms, p95 {row['p95_ms']} ms (not a mark)")
    for label, row in prepare_comparison.items():
        print(f"keyword call, {label}: p50 {row['p50_ms']} ms, p95 {row['p95_ms']} ms over {row['calls']} calls")
    for entry in report["model_files"]:
        print(f"model file {entry['file']} {entry['sha256']}")
    print(f"report: {target.as_posix()}")
    for problem in problems:
        print(f"FAIL  {problem}", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
