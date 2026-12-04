"""Load every catalogue document into Postgres through the platform pipeline, then check the store.

    KP_DATABASE_URL=postgresql://postgres:...@localhost:5432/kp python scripts/load_corpus.py [--ner] [--today D]

Checks, each failing the run: exactly one current version per family, and it is the one the independent oracle
(``eval/oracle.py``, written from the catalogue alone) calls current; no chunk of a superseded version is marked
current; the scanned PDF is in quarantine and nothing of it is in the index. Local databases only.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from eval import oracle  # noqa: E402
from kplatform import connectors, ner  # noqa: E402
from kplatform.store import PgStore, is_local_dsn  # noqa: E402


def check(store: PgStore) -> list[str]:
    problems: list[str] = []
    expected = oracle.current_ids(oracle.load())
    current = store.current_by_family()
    served = {doc_id for ids in current.values() for doc_id in ids}
    for family, ids in current.items():
        if len(ids) != 1:
            problems.append(f"family {family}: {len(ids)} current versions {ids}")
    indexed_expected = expected - {"a-br-fire-safety-scan"}
    if served != indexed_expected:
        problems.append(
            f"current set differs from the oracle: extra {sorted(served - indexed_expected)},"
            f" missing {sorted(indexed_expected - served)}"
        )
    stale = store.stale_chunks_marked_current()
    if stale:
        problems.append(f"{stale} chunk(s) of a superseded version marked current")
    if store.count("quarantine") != 1:
        problems.append(f"quarantine holds {store.count('quarantine')} documents, expected 1 (the scanned PDF)")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--ner", action="store_true", help="add the NER name finder (needs requirements-platform)")
    parser.add_argument("--today", type=date.fromisoformat, default=date.today())
    parser.add_argument(
        "--chunker", choices=["structure", "fixed"], default="structure", help="fixed = the chunking ablation"
    )
    args = parser.parse_args(argv)

    dsn = os.environ.get("KP_DATABASE_URL", "")
    if not dsn or not is_local_dsn(dsn):
        print("FAIL  KP_DATABASE_URL must name a local database (localhost)", file=sys.stderr)
        return 2
    if args.ner and not ner.available():
        print("FAIL  --ner needs spaCy and en_core_web_sm (requirements-platform.txt)", file=sys.stderr)
        return 2
    store = PgStore(dsn)
    try:
        store.init_schema()
        store.reset()
        started = time.perf_counter()
        results = connectors.poll_once(
            connectors.FolderConnector(), store, {}, args.today, ner.find_names if args.ner else None, args.chunker
        )
        seconds = time.perf_counter() - started
        problems = check(store)
        print(
            f"loaded {len(results)} documents in {seconds:.1f} s: {store.count('documents')} indexed,"
            f" {store.count('quarantine')} quarantined, {store.count('chunks')} chunks,"
            f" {store.count('chunk_terms')} keyword rows, {store.count('lineage_events')} lineage events"
        )
        print(f"current versions: {sum(len(v) for v in store.current_by_family().values())} families")
    finally:
        store.close()
    for problem in problems:
        print(f"FAIL  {problem}", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
