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
    pii = report["pii_recall_rules_only"]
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


def test_fixed_chunker_report(tmp_path: Path) -> None:
    assert ingest_corpus.main(["--skip-public", "--chunker", "fixed", "--out", str(tmp_path)]) == 0
    assert (tmp_path / "ingest-fixed-hotel-only.json").exists()
