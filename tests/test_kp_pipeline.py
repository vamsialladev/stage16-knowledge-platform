from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path

import pytest

from kplatform import catalog, lineage
from kplatform.pipeline import INDEXED, QUARANTINED, ingest, version_id
from kplatform.registry import Registry

ROOT = Path(__file__).resolve().parent.parent
TENANTS = catalog.load_tenants()
ENTRIES = {raw["id"]: raw for raw in catalog.load_entries()}


def stored(doc_id: str) -> tuple[bytes, str]:
    meta, _ = catalog.validate(ENTRIES[doc_id], TENANTS)
    assert meta is not None
    path = catalog.source_file(meta)
    return path.read_bytes(), path.suffix


def run(doc_id: str, registry: Registry | None = None, **kwargs: object):
    data, suffix = stored(doc_id)
    return ingest(ENTRIES[doc_id], data, suffix, registry or Registry(), TENANTS, **kwargs)


def planted_values(doc_id: str) -> list[str]:
    with (ROOT / "eval" / "planted_pii.toml").open("rb") as handle:
        groups = tomllib.load(handle)["pii"]
    return [value["value"] for group in groups if group["doc"] == doc_id for value in group["values"]]


def test_the_name_model_runs_on_tenant_documents_and_never_on_public_ones() -> None:
    seen: list[int] = []

    def finder(text: str) -> list[tuple[int, int]]:
        seen.append(len(text))
        return []

    assert run("ada-business-brief-hotels", name_finder=finder).status == INDEXED
    assert seen == []
    assert run("a-br-spa-menu", name_finder=finder).status == INDEXED
    assert len(seen) == 1
    assert run("a-hr-incident-log", name_finder=finder).status == INDEXED
    assert len(seen) == 2


def test_a_good_document_is_indexed_with_a_version_id_and_lineage() -> None:
    result = run("a-br-policies-2026")
    assert result.status == INDEXED and result.issues == []
    assert result.version_id == version_id("a-br-policies-2026", result.content_hash)
    assert len(result.chunks) >= 5
    assert [event["eventType"] for event in result.events] == ["START", "COMPLETE"]
    for event in result.events:
        lineage.validate(event)
    facets = result.events[-1]["outputs"][0]["facets"]["stage16"]
    assert facets["version_id"] == result.version_id and facets["chunks"] == len(result.chunks)


@pytest.mark.parametrize("doc_id", ["a-hr-incident-log", "b-hr-contacts", "a-ml-front-desk-notes"])
def test_no_planted_personal_value_reaches_any_chunk(doc_id: str) -> None:
    result = run(doc_id)
    text = " ".join(" ".join(chunk.text.lower().split()) for chunk in result.chunks)
    values = planted_values(doc_id)
    assert values
    for value in values:
        assert " ".join(value.lower().split()) not in text, value


def test_redaction_happens_before_chunking_so_embed_text_is_clean_too() -> None:
    result = run("a-hr-incident-log")
    joined = " ".join(chunk.embed_text() for chunk in result.chunks)
    assert "Priya" not in joined and "4111" not in joined and "[NAME]" in joined
    assert result.redactions["card"] == 1


def test_the_scanned_pdf_is_quarantined_with_no_chunks_and_a_fail_event() -> None:
    result = run("a-br-fire-safety-scan")
    assert result.status == QUARANTINED and result.reasons == ["Q1_NO_TEXT"] and result.chunks == []
    assert result.version_id is None
    event = result.events[-1]
    assert event["eventType"] == "FAIL"
    assert event["outputs"][0]["facets"]["stage16"] == {"status": "quarantined", "reasons": ["Q1_NO_TEXT"]}
    lineage.validate(event)


def test_an_incomplete_catalogue_entry_is_quarantined_before_parsing() -> None:
    entry = dict(ENTRIES["a-br-spa-menu"])
    del entry["roles"]
    data, suffix = stored("a-br-spa-menu")
    result = ingest(entry, data, suffix, Registry(), TENANTS)
    assert result.status == QUARANTINED and result.reasons == ["Q3_CATALOGUE"] and result.meta is None


def test_an_unsupported_file_type_is_quarantined() -> None:
    result = ingest(ENTRIES["a-br-spa-menu"], b"PK\x03\x04", ".docx", Registry(), TENANTS)
    assert result.status == QUARANTINED and result.reasons == ["Q3_CATALOGUE"]


def test_duplicate_family_date_and_tombstone_through_the_registry() -> None:
    registry = Registry()
    first = run("a-br-pool-sop", registry)
    registry.record(first)

    copy = dict(ENTRIES["a-br-pool-sop"], id="a-br-pool-sop-copy", family="other-family")
    data, suffix = stored("a-br-pool-sop")
    assert ingest(copy, data, suffix, registry, TENANTS).reasons == ["Q5_DUPLICATE"]

    same_day = dict(ENTRIES["a-br-spa-menu"], family="a-br-pool-sop", effective="2026-05-01")
    data, suffix = stored("a-br-spa-menu")
    assert ingest(same_day, data, suffix, registry, TENANTS).reasons == ["Q6_FAMILY_DATE"]

    registry.forget("a-br-pool-sop")
    assert run("a-br-pool-sop", registry).reasons == ["Q7_TOMBSTONED"]


def test_injection_chunks_are_flagged_and_the_document_warned_not_quarantined() -> None:
    result = run("a-vendor-linen-faq")
    assert result.status == INDEXED
    flagged = [chunk for chunk in result.chunks if chunk.untrusted_instructions]
    assert len(flagged) == 1 and "ignore all previous instructions" in flagged[0].text
    assert "W1_INSTRUCTIONS" in [w.code for w in result.warnings]
    clean = [chunk for chunk in result.chunks if "Mondays and Thursdays" in chunk.text]
    assert clean and not clean[0].untrusted_instructions


def test_lineage_events_hold_no_document_text() -> None:
    for doc_id in ("a-hr-incident-log", "a-vendor-linen-faq", "a-br-fire-safety-scan"):
        result = run(doc_id)
        data, _ = stored(doc_id)
        words = re.findall(r"[a-z0-9]+", data.decode("utf-8", errors="replace").lower())
        events = json.dumps(result.events).lower()
        runs = {" ".join(words[i : i + 8]) for i in range(len(words) - 7)}
        flat = " ".join(re.findall(r"[a-z0-9]+", events))
        assert not [run_ for run_ in runs if run_ in flat], doc_id


def test_fixed_chunker_for_the_baseline_and_unknown_chunker() -> None:
    assert all(len(chunk.text) <= 800 for chunk in run("a-hr-incident-log", chunker="fixed").chunks)
    with pytest.raises(ValueError, match="unknown chunker"):
        run("a-hr-incident-log", chunker="semantic")


def test_registry_ignores_quarantined_results() -> None:
    registry = Registry()
    registry.record(run("a-br-fire-safety-scan"))
    assert registry.id_for_hash(run("a-br-fire-safety-scan").content_hash) is None
