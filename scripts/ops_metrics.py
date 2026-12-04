"""Operations metrics of registration 001: ingest latency (O2) and freshness lag (O3), real models, real clock.

    KP_DATABASE_URL=postgresql://...@localhost:5432/kp python scripts/ops_metrics.py ingest --runs 3
    KP_DATABASE_URL=postgresql://...@localhost:5432/kp python scripts/ops_metrics.py freshness --changes 20

**ingest:** every catalogue document whose file is under 1 MB goes through ``Platform.ingest`` (parse, quality gate,
redaction with the NER model, chunking, one-transaction write, vectors, cache clear) into an empty database; the time
is from reading the file to "servable". Models are loaded before timing (a process start cost, not a per-document
one). Three runs; the worst run's p95 is compared with the mark.

**freshness:** a synthetic SOP family in a temporary folder and catalogue. The platform polls every 60 seconds, as
deployed (ADR 0006). A new version is written at a random moment (seed 16); the lag runs from the moment its file
and catalogue entry are written until a search as the permitted principal returns the new version and no older one.
Then the next change follows after a random 5 to 65 seconds. Wall-clock time, real Postgres, real models.

Writes ``<out>/ingest-latency.json`` or ``<out>/freshness.json``. Local databases only; the database is reset.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import random
import sys
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from kplatform.access import Principal  # noqa: E402

MAX_BYTES = 1_000_000
POLL_SECONDS = 60.0
FAMILY = "a-ops-freshness-sop"
WHO = Principal("tenant-a", "beach-resort", "staff")
QUERY = "Which towel change code is in force for the linen room?"


def nearest_rank(values: list[float], q: float) -> float:
    ordered = sorted(values)
    return ordered[max(1, math.ceil(q * len(ordered))) - 1]


def version_doc_id(n: int) -> str:
    return f"{FAMILY}-v{n:02d}"


def version_text(n: int, code: str) -> str:
    return (
        "# Linen room standard operating procedure\n\n"
        f"Version {n}. The towel change code in force for the linen room is {code}. Staff quote this code on every "
        "towel change slip. Older codes are withdrawn when a new version is issued.\n"
    )


def catalog_entry(n: int, base: date) -> str:
    """A catalogue block for version ``n``; effective dates rise by one day per version and stay in the past."""
    return (
        "[[doc]]\n"
        f'id = "{version_doc_id(n)}"\n'
        f'path = "synthetic/ops/linen_sop_v{n:02d}.md"\n'
        'tenant = "tenant-a"\n'
        'properties = ["beach-resort"]\n'
        'roles = ["staff", "manager"]\n'
        'classification = "internal"\n'
        f'family = "{FAMILY}"\n'
        f'effective = "{(base + timedelta(days=n)).isoformat()}"\n'
        'source = "stage16"\n'
        'trust = "owned"\n\n'
    )


def write_version(root: Path, n: int, code: str, base: date) -> None:
    """The document file first, then its catalogue entry (appended), as a data owner would publish it."""
    path = root / "synthetic" / "ops" / f"linen_sop_v{n:02d}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(version_text(n, code), encoding="utf-8", newline="\n")
    with (root / "catalog.toml").open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(catalog_entry(n, base))


def served(doc_ids: list[str], n: int) -> bool:
    """Version ``n`` is returned and no older version of the family is."""
    family = [d for d in doc_ids if d.startswith(FAMILY)]
    return version_doc_id(n) in family and all(d == version_doc_id(n) for d in family)


@dataclass
class Change:
    version: int
    written_at: float
    seconds_since_last_poll: float
    served_at: float | None = None
    probes: int = 0

    @property
    def lag_s(self) -> float | None:
        return None if self.served_at is None else self.served_at - self.written_at


def run_freshness(
    sync: Callable[[], Any],
    search: Callable[[], list[str]],
    write: Callable[[int], None],
    changes: int,
    rng: random.Random,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
    give_up_s: float = 600.0,
) -> list[Change]:
    """One thread: poll every POLL_SECONDS, write the next version at a random moment, probe until it is served."""
    write(0)
    sync()
    last_poll = clock()
    next_poll = last_poll + POLL_SECONDS
    done: list[Change] = []
    next_write = clock() + rng.uniform(5, 65)
    pending: Change | None = None
    while len(done) < changes:
        now = clock()
        if now >= next_poll:
            sync()
            last_poll = now
            next_poll += POLL_SECONDS
            continue
        if pending is None and now >= next_write:
            n = len(done) + 1
            write(n)
            pending = Change(n, clock(), now - last_poll)
            continue
        if pending is not None:
            ids = search()
            pending.probes += 1
            if served(ids, pending.version):
                pending.served_at = clock()
                done.append(pending)
                pending = None
                next_write = clock() + rng.uniform(5, 65)
                continue
            if clock() - pending.written_at > give_up_s:
                done.append(pending)  # never served: reported as a failure, lag None
                pending = None
                next_write = clock() + rng.uniform(5, 65)
                continue
        sleep(0.25)
    return done


def summarise_freshness(changes: list[Change], mark_s: float) -> dict[str, Any]:
    lags = [c.lag_s for c in changes if c.lag_s is not None]
    missed = [c.version for c in changes if c.lag_s is None]
    p95 = round(nearest_rank(lags, 0.95), 1) if lags else None
    return {
        "changes": len(changes),
        "never_served": missed,
        "p50_s": round(nearest_rank(lags, 0.50), 1) if lags else None,
        "p95_s": p95,
        "max_s": round(max(lags), 1) if lags else None,
        "mark_p95_s": mark_s,
        "result": "PASS" if p95 is not None and not missed and p95 <= mark_s else "FAIL",
        "per_change": [
            {
                "version": c.version,
                "lag_s": None if c.lag_s is None else round(c.lag_s, 2),
                "seconds_since_last_poll": round(c.seconds_since_last_poll, 1),
                "probes": c.probes,
            }
            for c in changes
        ],
    }


def summarise_ingest(runs: list[dict[str, float]], mark_s: float) -> dict[str, Any]:
    per_run = [
        {
            "documents": len(r),
            "p50_s": round(nearest_rank(list(r.values()), 0.5), 3),
            "p95_s": round(nearest_rank(list(r.values()), 0.95), 3),
            "max_s": round(max(r.values()), 3),
        }
        for r in runs
    ]
    worst = max(per_run, key=lambda r: r["p95_s"])
    return {
        "per_run": per_run,
        "worst_run_p95_s": worst["p95_s"],
        "mark_p95_s": mark_s,
        "result": "PASS" if worst["p95_s"] <= mark_s else "FAIL",
        "per_document_s": {doc: [round(r[doc], 3) for r in runs] for doc in runs[0]},
    }


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - needs Postgres and the real models (CI)
    import tomllib

    from kplatform import catalog, config, connectors, models, ner
    from kplatform.search import Searcher
    from kplatform.service import Platform
    from kplatform.store import PgStore, is_local_dsn

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="what", required=True)
    ing = sub.add_parser("ingest")
    ing.add_argument("--runs", type=int, default=3)
    fresh = sub.add_parser("freshness")
    fresh.add_argument("--changes", type=int, default=20)
    fresh.add_argument("--seed", type=int, default=16)
    parser.add_argument("--out", type=Path, default=ROOT / "results" / "ops")
    args = parser.parse_args(argv)

    dsn = os.environ.get("KP_DATABASE_URL", "")
    if not dsn or not is_local_dsn(dsn):
        print("FAIL  KP_DATABASE_URL must name a local database (localhost)", file=sys.stderr)
        return 2
    if not ner.available():
        print("FAIL  the NER model is needed (requirements-platform.txt)", file=sys.stderr)
        return 2
    marks = tomllib.loads((ROOT / "eval" / "marks.toml").read_text("utf-8"))["operations"]
    cfg = config.load()
    embedder = models.FastEmbedder(cfg.embedding, cfg.embedding_dim, cfg.query_instruction)
    reranker = models.FastReranker(cfg.reranker)
    embedder.embed_passages(["warm up"])  # load the models before any timing
    embedder.embed_query("warm up")
    reranker.score("warm up", ["warm up"])
    ner.find_names("Warm up with Jane Doe.")
    store = PgStore(dsn)
    args.out.mkdir(parents=True, exist_ok=True)
    try:
        store.init_schema()
        if args.what == "ingest":
            items = [
                i for i in connectors.FolderConnector().scan() if i.path.is_file() and i.path.stat().st_size < MAX_BYTES
            ]
            runs: list[dict[str, float]] = []
            for _ in range(args.runs):
                store.reset()
                platform = Platform(
                    store, Searcher(store, embedder, reranker, cfg.search), embedder, name_finder=ner.find_names
                )
                timings: dict[str, float] = {}
                for item in items:
                    started = time.perf_counter()
                    platform.ingest(item.entry, item.path.read_bytes(), item.path.suffix, item.path.name)
                    timings[str(item.entry["id"])] = time.perf_counter() - started
                runs.append(timings)
            report = summarise_ingest(runs, marks["ingest_latency_p95_s_max"])
            target = args.out / "ingest-latency.json"
        else:
            store.reset()
            rng = random.Random(args.seed)  # noqa: S311 - a reproducible schedule, not security
            base = date(2025, 1, 1)
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / "catalog.toml").write_text("", encoding="utf-8")
                connector = connectors.FolderConnector(root / "catalog.toml", root)
                platform = Platform(
                    store,
                    Searcher(store, embedder, reranker, cfg.search),
                    embedder,
                    tenants=catalog.load_tenants(),
                    name_finder=ner.find_names,
                )
                known: dict[str, str] = {}
                codes = [f"LX{rng.randrange(10**6):06d}" for _ in range(args.changes + 1)]
                changes = run_freshness(
                    sync=lambda: platform.sync(connector, known),
                    search=lambda: platform.search(QUERY, WHO).doc_ids,
                    write=lambda n: write_version(root, n, codes[n], base),
                    changes=args.changes,
                    rng=rng,
                )
            report = summarise_freshness(changes, marks["freshness_lag_p95_s_max"])
            target = args.out / "freshness.json"
    finally:
        store.close()
    report["commit"] = os.environ.get("GITHUB_SHA", "local")
    report["actions_run"] = os.environ.get("GITHUB_RUN_ID", "local")
    target.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: v for k, v in report.items() if not k.startswith("per_")}, indent=2))
    # The marks are reported PASS or FAIL, not enforced here (handoff A41); a version never served is a broken data
    # path and fails the job.
    if report.get("never_served"):
        print(f"FAIL  versions never served: {report['never_served']}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
