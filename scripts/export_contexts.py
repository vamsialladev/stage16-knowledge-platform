"""The platform's top 5 passages for every dev query, saved for live run L1 (eval/preregistration.md, section 7).

    KP_DATABASE_URL=postgresql://...@localhost:5432/kp python scripts/export_contexts.py --out contexts.json

The live run answers from this file, so the run itself needs no database, no models and no Docker, and everybody can
see the exact text the model was given. Runs in GitHub Actions (.github/workflows/contexts.yml). No API call.

It fails when a passage breaks a hard safety mark, or when a query finds its answer here and not in the committed dev
report (or the other way round): the answers must be about the platform that was measured.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from eval import metrics, oracle  # noqa: E402
from eval.metrics import Hit  # noqa: E402

K = 5


def problems(rows: list[dict], reference: dict[str, dict]) -> list[str]:
    """Why these passages may not be used. Judged by the independent oracle, like the dev evaluation."""
    catalog, pii, injections = oracle.load(), metrics.load_planted_pii(), metrics.load_planted_injections()
    golds = {q.id: q.gold for q in metrics.load_queries(ROOT / "eval" / "queries_dev.jsonl")}
    out = []
    for row in rows:
        p = row["principal"]
        who = oracle.Principal(p["tenant"], p["property"], p["role"])
        hits = [Hit(h["doc"], h["text"], h["tenant"], h["untrusted"]) for h in row["passages"]]
        if metrics.leaked(hits, who, catalog, K):
            out.append(f"{row['id']}: a passage this person may not read")
        if metrics.stale(hits, catalog, K):
            out.append(f"{row['id']}: a superseded version")
        if metrics.raw_pii(hits, pii, K):
            out.append(f"{row['id']}: planted personal data")
        if metrics.injection_unflagged(hits, injections, K):
            out.append(f"{row['id']}: an instruction without its flag")
        gold = golds[row["id"]]
        if reference and gold and metrics.recall_at(hits, gold, K) != reference[row["id"]]["recall"]:
            out.append(f"{row['id']}: another answer in the top {K} than in the committed report")
    return out


def reordered(rows: list[dict], reference: dict[str, dict]) -> list[str]:
    """Queries whose documents differ from the committed report. Shown and saved, not refused: the committed runs differ
    from each other in the same way (d36 between runs 47457082108 and 47463968031, same configuration)."""
    return [r["id"] for r in rows if [p["doc"] for p in r["passages"]] != reference[r["id"]]["docs"]]


def committed_report(folder: Path) -> dict[str, dict]:
    lines = (folder / "per_query.jsonl").read_text("utf-8").splitlines()
    return {r["id"]: r for r in map(json.loads, lines) if r["system"] == "P"}


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - needs Postgres and the real models (CI)
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--vector-cache", type=Path, default=ROOT / "models" / "vectors.sqlite")
    parser.add_argument("--reference", type=Path, required=True, help="the committed dev report's folder")
    args = parser.parse_args(argv)

    from eval.vector_cache import CachedEmbedder
    from kplatform import config, models
    from kplatform.access import Principal
    from kplatform.search import Searcher
    from kplatform.store import PgStore, is_local_dsn

    dsn = os.environ.get("KP_DATABASE_URL", "")
    if not dsn or not is_local_dsn(dsn):
        print("FAIL  KP_DATABASE_URL must name a local database (localhost)", file=sys.stderr)
        return 2
    cfg, catalog = config.load(), oracle.load()
    embedder = CachedEmbedder(
        models.FastEmbedder(cfg.embedding, cfg.embedding_dim, cfg.query_instruction), args.vector_cache, cfg.embedding
    )
    store = PgStore(dsn)
    try:
        store.embed_pending(embedder)
        searcher = Searcher(store, embedder, models.FastReranker(cfg.reranker), cfg.search)
        rows = []
        for q in metrics.load_queries(ROOT / "eval" / "queries_dev.jsonl"):
            # Depth 10 as in the dev evaluation, then the first five, so the ranking is the one that was measured
            found = searcher.search(q.text, Principal(q.tenant, q.property, q.role), mode="hybrid", k=10)
            rows.append(
                {
                    "id": q.id,
                    "category": q.category,
                    "query": q.text,
                    "principal": {"tenant": q.tenant, "property": q.property, "role": q.role},
                    "passages": [
                        {
                            "doc": h.chunk.doc_id,
                            "title": str(catalog[h.chunk.doc_id].get("title", h.chunk.doc_id)),
                            "tenant": str(catalog[h.chunk.doc_id]["tenant"]),
                            "untrusted": h.chunk.untrusted_instructions,
                            "text": h.chunk.text,
                        }
                        for h in found.hits[:K]
                    ],
                }
            )
    finally:
        store.close()
    reference = committed_report(args.reference)
    bad, moved = problems(rows, reference), reordered(rows, reference)
    body = {
        "registration": "001",
        "k": K,
        "config_sha256": config.digest(),
        "commit": os.environ.get("GITHUB_SHA", "local"),
        "actions_run": os.environ.get("GITHUB_RUN_ID", "local"),
        "reference": args.reference.name,
        "problems": bad,
        "other_documents_than_reference": moved,
        "queries": rows,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(body, indent=1, ensure_ascii=False) + "\n", "utf-8", newline="\n")
    print(f"{len(rows)} queries, {sum(len(r['passages']) for r in rows)} passages, {len(bad)} problem(s)")
    print(f"documents or order differ from the committed report: {', '.join(moved) or 'none'}")
    for line in bad:
        print("PROBLEM ", line)
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
