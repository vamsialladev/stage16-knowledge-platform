"""The corpus report on the hotel documents (the public ones are large; CI's ingest job covers them)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from kplatform import pipeline
from scripts import ingest_corpus


def test_hotel_documents_ingest_cleanly(tmp_path: Path) -> None:
    assert ingest_corpus.main(["--skip-public", "--out", str(tmp_path)]) == 0
    report = json.loads((tmp_path / "ingest-structure-hotel-only.json").read_text(encoding="utf-8"))
    assert report["documents"] == 23 and report["indexed"] == 22
    assert report["problems"] == []
    assert report["injection"]["documents_with_flags"] == ["a-ml-front-desk-notes", "a-vendor-linen-faq"]
    assert report["gold_spans_dev"]["unreachable"] == []
    assert report["pii_mode"] == "rules"
    pii = report["pii_recall_planted"]
    assert pii["total"] == 20 and pii["caught"] == 20 and pii["missed"] == []


def test_an_unflagged_injection_fails_the_report(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pipeline.injection, "is_untrusted", lambda text: False)
    assert ingest_corpus.main(["--skip-public", "--out", str(tmp_path)]) == 1


def test_a_good_document_quarantined_fails_the_report(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pipeline.quality, "MIN_CHARS_OTHER", 10_000)
    assert ingest_corpus.main(["--skip-public", "--out", str(tmp_path)]) == 1


def test_the_expected_quarantine_must_happen(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pipeline.quality, "MIN_CHARS_PER_PAGE", 0)
    monkeypatch.setattr(pipeline.quality, "MIN_CHARS_OTHER", 0)
    assert ingest_corpus.main(["--skip-public", "--out", str(tmp_path)]) == 1


def test_a_public_document_flooded_with_redactions_fails_the_report() -> None:
    import dataclasses

    from kplatform.catalog import Issue

    results, _ = ingest_corpus.run("structure", skip_public=True)
    target = next(r for r in results if r.doc_id == "a-br-policies-2026")
    assert target.meta is not None
    target.meta = dataclasses.replace(target.meta, tenant="public")
    target.warnings.append(Issue("W2_HIGH_PII", "435 personal-data values redacted"))
    found = ingest_corpus.problems(results, ingest_corpus.summary(results, "structure"))
    assert any("redactions in a public document" in problem for problem in found)


def test_fixed_chunker_report(tmp_path: Path) -> None:
    assert ingest_corpus.main(["--skip-public", "--chunker", "fixed", "--out", str(tmp_path)]) == 0
    assert (tmp_path / "ingest-fixed-hotel-only.json").exists()
