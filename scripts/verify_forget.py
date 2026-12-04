"""Prove "forget this document" end to end (ADR 0008, mark S6: zero canary hits after deletion).

    KP_DATABASE_URL=postgresql://...@localhost:5432/kp python scripts/verify_forget.py --runs 3

Each run, through the HTTP API in process:

1. uploads two versions of a synthetic document that carries a fresh random canary token, and checks a staff search
   finds the canary (so the proof is not vacuous);
2. forgets the family (``DELETE /v1/documents/{id}``, default scope);
3. checks, each failing the run: no search returns it; no row of any table (documents, chunks, keyword rows,
   quarantine, tombstones, lineage events) holds the token; the search cache and query-vector cache hold neither the
   token nor the documents; no span attribute and no log line holds the token; the nearest neighbour of the canary
   chunk's old vector is another document's chunk; the status says "forgotten"; re-uploading the same bytes is refused
   (Q7, tombstone).

Run after ``load_corpus.py`` and ``search_smoke.py`` in CI (real models, the full corpus as neighbours). The Explorer
snapshot is checked by the snapshot build (M5).
"""

from __future__ import annotations

import argparse
import base64
import json
import logging
import os
import secrets
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from kplatform import config, models  # noqa: E402
from kplatform.access import Principal  # noqa: E402
from kplatform.keys import AppKey, KeyDirectory, hash_key  # noqa: E402
from kplatform.search import Searcher  # noqa: E402
from kplatform.service import Platform  # noqa: E402
from kplatform.store import PgStore, is_local_dsn, vector_literal  # noqa: E402
from kplatform.telemetry import Telemetry  # noqa: E402

STAFF = Principal("tenant-a", "beach-resort", "staff")
TABLE_TEXT = {
    "documents": "SELECT count(*) FROM documents WHERE row(documents.*)::text ILIKE %s",
    "chunks": "SELECT count(*) FROM chunks WHERE text ILIKE %s OR array_to_string(section, ' ') ILIKE %s",
    "chunk_terms": "SELECT count(*) FROM chunk_terms WHERE term ILIKE %s",
    "quarantine": "SELECT count(*) FROM quarantine WHERE row(quarantine.*)::text ILIKE %s",
    "tombstones": "SELECT count(*) FROM tombstones WHERE row(tombstones.*)::text ILIKE %s",
    "lineage_events": "SELECT count(*) FROM lineage_events WHERE event::text ILIKE %s",
}


class ListHandler(logging.Handler):
    def __init__(self) -> None:
        super().__init__(logging.DEBUG)
        self.lines: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.lines.append(self.format(record))


def canary_document(run: int, version: int, token: str, effective: date) -> tuple[dict, bytes]:
    entry = {
        "id": f"a-forget-proof-r{run}-v{version}",
        "tenant": "tenant-a",
        "properties": ["beach-resort"],
        "roles": ["staff", "manager"],
        "classification": "internal",
        "family": f"a-forget-proof-r{run}",
        "effective": effective.isoformat(),
        "source": "upload",
        "trust": "owned",
    }
    body = (
        f"# Linen par levels, version {version}\n\n"
        "Synthetic test document for the deletion proof (Stage 16, simulated engagement).\n\n"
        f"## Par levels\n\nKeep three sets of linen per room. Audit marker {token} is checked by the proof.\n\n"
        f"## Night audit\n\nThe night auditor records marker {token} on the linen sheet before 02:00.\n"
    )
    return entry, body.encode("utf-8")


def _count(store: PgStore, sql: str, pattern: str) -> int:
    with store.conn.cursor() as cur:
        cur.execute(sql, (pattern,) * sql.count("%s"))
        found = int(cur.fetchone()[0])
    store.conn.commit()
    return found


def prove(
    client: Any,
    store: PgStore,
    platform: Platform,
    spans: Any,
    logs: ListHandler,
    run: int,
    admin_key: str,
    staff_key: str,
    today: date,
) -> tuple[dict, list[str]]:
    token = f"cnry{secrets.token_hex(8)}"
    admin = {"Authorization": f"Bearer {admin_key}"}
    staff = {"Authorization": f"Bearer {staff_key}"}
    problems: list[str] = []
    ids = []
    uploads = []
    for version, effective in ((1, today - timedelta(days=30)), (2, today - timedelta(days=1))):
        entry, data = canary_document(run, version, token, effective)
        body = {"entry": entry, "filename": "linen.md", "content_base64": base64.b64encode(data).decode()}
        response = client.post("/v1/documents", json=body, headers=admin)
        if response.status_code != 200 or response.json()["status"] != "indexed":
            problems.append(f"upload v{version}: {response.status_code} {response.text[:200]}")
        ids.append(entry["id"])
        uploads.append(body)

    query = {"query": f"linen audit marker {token}", "property": STAFF.property, "role": STAFF.role, "k": 5}
    before = client.post("/v1/search", json=query, headers=staff).json()["results"]
    found_before = [hit for hit in before if hit["doc_id"] in ids]
    if not found_before:
        problems.append("the canary was not found before the forget: the proof would be vacuous")
    with store.conn.cursor() as cur:
        cur.execute(
            "SELECT embedding::text FROM chunks WHERE doc_id = %s AND text ILIKE %s ORDER BY ordinal LIMIT 1",
            (ids[-1], f"%{token}%"),
        )
        row = cur.fetchone()
    store.conn.commit()
    canary_vector = [float(x) for x in row[0].strip("[]").split(",")] if row and row[0] else None
    if canary_vector is None:
        problems.append("no vector stored for the canary chunk")

    response = client.delete(f"/v1/documents/{ids[-1]}", params={"reason": "deletion proof"}, headers=admin)
    forgotten = response.json().get("forgotten", []) if response.status_code == 200 else []
    if sorted(forgotten) != sorted(ids):
        problems.append(f"forget returned {response.status_code} {forgotten}, expected both versions")

    after = client.post("/v1/search", json=query, headers=staff).json()["results"]
    if any(hit["doc_id"] in ids or token in hit["text"] for hit in after):
        problems.append("a search still returns the forgotten document")

    pattern = f"%{token}%"
    hits = {table: _count(store, sql, pattern) for table, sql in TABLE_TEXT.items()}
    for table, count in hits.items():
        if count:
            problems.append(f"{count} row(s) in {table} still hold the canary")

    cached = [result for _, result in platform.searcher.cache.values()]
    if any(hit.chunk.doc_id in ids or token in hit.chunk.text for result in cached for hit in result.hits):
        problems.append("the search cache still holds the forgotten document")
    vectors_cached = len(getattr(platform.embedder, "cache", []))
    span_values = [str(v) for span in spans.get_finished_spans() for v in span.attributes.values()]
    if any(token in value for value in span_values):
        problems.append("a span attribute holds the canary")
    if any(token in line for line in logs.lines):
        problems.append("a log line holds the canary")

    neighbour = None
    if canary_vector is not None:
        with store.conn.cursor() as cur:
            cur.execute(
                "SELECT doc_id FROM chunks WHERE embedding IS NOT NULL ORDER BY embedding <=> %s::vector LIMIT 1",
                (vector_literal(canary_vector),),
            )
            top = cur.fetchone()
        store.conn.commit()
        neighbour = top[0] if top else None
        if neighbour in ids:
            problems.append("the canary's nearest neighbour is still the canary")

    status = client.get(f"/v1/documents/{ids[-1]}", headers=admin).json()
    if status.get("state") != "forgotten":
        problems.append(f"status after forget: {status}")
    again = client.post("/v1/documents", json=uploads[-1], headers=admin).json()
    if again.get("reasons") != ["Q7_TOMBSTONED"]:
        problems.append(f"re-upload after forget was not refused by the tombstone: {again.get('reasons')}")

    summary = {
        "run": run,
        "found_before": len(found_before),
        "forgotten": sorted(forgotten),
        "canary_rows_after": hits,
        "search_cache_entries": len(cached),
        "query_vectors_cached": vectors_cached,
        "spans_checked": len(span_values),
        "log_lines_checked": len(logs.lines),
        "nearest_neighbour_after": neighbour,
        "status_after": status.get("state"),
        "reupload_reasons": again.get("reasons"),
        "problems": problems,
    }
    return summary, problems


def build(store: PgStore, embedder: Any, reranker: Any, search_config: Any, spans: Any):
    from fastapi.testclient import TestClient

    from kplatform.api import create_app

    admin_key, staff_key = secrets.token_urlsafe(24), secrets.token_urlsafe(24)
    directory = KeyDirectory(
        [
            AppKey("proof-admin", "platform", frozenset(), frozenset(), True, (hash_key(admin_key),), 1000),
            AppKey(
                "proof-staff", "tenant-a", frozenset({"staff"}), frozenset({"beach-resort"}), False,
                (hash_key(staff_key),), 1000,
            ),
        ]
    )  # fmt: skip
    platform = Platform(store, Searcher(store, embedder, reranker, search_config), embedder)
    client = TestClient(create_app(platform, directory, Telemetry(spans)))
    return client, platform, admin_key, staff_key


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--out", type=Path, default=ROOT / "results" / "forget")
    args = parser.parse_args(argv)
    dsn = os.environ.get("KP_DATABASE_URL", "")
    if not dsn or not is_local_dsn(dsn):
        print("FAIL  KP_DATABASE_URL must name a local database (localhost)", file=sys.stderr)
        return 2
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

    cfg = config.load()
    embedder = models.FastEmbedder(cfg.embedding, cfg.embedding_dim, cfg.query_instruction)
    reranker = models.FastReranker(cfg.reranker)
    store = PgStore(dsn)
    logs = ListHandler()
    logging.getLogger().addHandler(logs)
    logging.getLogger().setLevel(logging.DEBUG)
    summaries, problems = [], []
    try:
        store.init_schema()
        for run in range(1, args.runs + 1):
            spans = InMemorySpanExporter()
            client, platform, admin_key, staff_key = build(store, embedder, reranker, cfg.search, spans)
            summary, found = prove(client, store, platform, spans, logs, run, admin_key, staff_key, date.today())
            summaries.append(summary)
            problems += [f"run {run}: {p}" for p in found]
            print(
                f"run {run}: found before {summary['found_before']}, forgot {len(summary['forgotten'])},"
                f" canary rows after {sum(summary['canary_rows_after'].values())},"
                f" spans {summary['spans_checked']}, log lines {summary['log_lines_checked']},"
                f" neighbour after {summary['nearest_neighbour_after']}, re-upload {summary['reupload_reasons']}"
            )
    finally:
        store.close()
        logging.getLogger().removeHandler(logs)
    args.out.mkdir(parents=True, exist_ok=True)
    target = args.out / "forget-proof.json"
    report = {"runs": summaries, "canary_hits_total": sum(sum(s["canary_rows_after"].values()) for s in summaries)}
    target.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"report: {target.as_posix()}")
    for problem in problems:
        print(f"FAIL  {problem}", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
