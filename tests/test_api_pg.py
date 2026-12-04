"""API v1 over Postgres (CI's service only): ingest, status, lineage, and the deletion proof with test-only model
stand-ins. CI also runs ``scripts/verify_forget.py`` three times with the real models."""

from __future__ import annotations

import base64
import logging
from datetime import date
from typing import Any

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("opentelemetry.sdk")

from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from kplatform import catalog
from kplatform.config import SearchConfig
from kplatform.pipeline import ingest
from scripts import verify_forget
from tests.fakes import HashEmbedder, OverlapReranker

TODAY = date(2026, 12, 4)
LOADED = ("a-br-policies-2024", "a-br-policies-2026", "a-housekeeping-sop", "a-br-fire-safety-scan", "a-br-spa-menu")


def load_some(store: Any) -> None:
    tenants = catalog.load_tenants()
    entries = {raw["id"]: raw for raw in catalog.load_entries()}
    for doc_id in LOADED:
        meta, _ = catalog.validate(entries[doc_id], tenants)
        path = catalog.source_file(meta)
        store.apply(ingest(entries[doc_id], path.read_bytes(), path.suffix, store, tenants), TODAY)


@pytest.fixture
def api(store: Any) -> tuple[Any, Any, Any, str, str, InMemorySpanExporter]:
    load_some(store)
    embedder = HashEmbedder(dim=384)
    store.embed_pending(embedder)
    spans = InMemorySpanExporter()
    client, platform, admin_key, staff_key = verify_forget.build(
        store, embedder, OverlapReranker(), SearchConfig(), spans
    )
    return client, platform, store, admin_key, staff_key, spans


def test_the_deletion_proof_passes_and_is_not_vacuous(api: tuple) -> None:
    client, platform, store, admin_key, staff_key, spans = api
    logs = verify_forget.ListHandler()
    logging.getLogger().addHandler(logs)
    try:
        summary, problems = verify_forget.prove(client, store, platform, spans, logs, 1, admin_key, staff_key, TODAY)
    finally:
        logging.getLogger().removeHandler(logs)
    assert problems == []
    assert summary["found_before"] > 0
    assert len(summary["forgotten"]) == 2
    assert sum(summary["canary_rows_after"].values()) == 0
    assert summary["spans_checked"] > 0 and summary["status_after"] == "forgotten"
    assert summary["reupload_reasons"] == ["Q7_TOMBSTONED"]


def test_status_and_lineage_through_the_api(api: tuple) -> None:
    client, _, _, admin_key, _, _ = api
    admin = {"Authorization": f"Bearer {admin_key}"}
    indexed = client.get("/v1/documents/a-br-policies-2026", headers=admin).json()
    assert indexed["state"] == "indexed" and indexed["current"] is True and indexed["chunks_without_vector"] == 0
    assert client.get("/v1/documents/a-br-policies-2024", headers=admin).json()["current"] is False
    held = client.get("/v1/documents/a-br-fire-safety-scan", headers=admin).json()
    assert held["state"] == "quarantined" and held["reasons"] == ["Q1_NO_TEXT"]
    events = client.get("/v1/lineage/a-br-spa-menu", headers=admin).json()["events"]
    assert [event["eventType"] for event in events] == ["START", "COMPLETE"]


def test_forget_one_version_revives_the_previous_one(api: tuple) -> None:
    client, _, _, admin_key, staff_key, _ = api
    admin = {"Authorization": f"Bearer {admin_key}"}
    response = client.delete(
        "/v1/documents/a-br-policies-2026", params={"reason": "owner request", "scope": "version"}, headers=admin
    )
    assert response.json() == {"forgotten": ["a-br-policies-2026"], "now_current": ["a-br-policies-2024"]}
    staff = {"Authorization": f"Bearer {staff_key}"}
    body = {"query": "late checkout fee", "property": "beach-resort", "role": "staff"}
    assert "a-br-policies-2026" not in {
        hit["doc_id"] for hit in client.post("/v1/search", json=body, headers=staff).json()["results"]
    }


def test_an_upload_with_a_bad_catalogue_entry_is_quarantined(api: tuple) -> None:
    client, _, _, admin_key, _, _ = api
    body = {
        "entry": {"id": "a-bad-entry", "tenant": "tenant-a"},
        "filename": "x.md",
        "content_base64": base64.b64encode(b"# Title\n\nSome text that is long enough.").decode(),
    }
    result = client.post("/v1/documents", json=body, headers={"Authorization": f"Bearer {admin_key}"}).json()
    assert result["status"] == "quarantined" and result["reasons"] == ["Q3_CATALOGUE"] and result["embedded"] == 0
