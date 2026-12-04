from __future__ import annotations

from pathlib import Path

import pytest

from scripts import fetch_corpus
from tests import conftest

MANIFEST = """[[document]]
id = "a"
format = "pdf"
sha256 = ""

[[document]]
id = "b"
format = "html"
sha256 = ""
"""


def test_pin_hashes_fills_only_the_named_entry() -> None:
    text = fetch_corpus.pin_hashes(MANIFEST, {"b": "f" * 64})
    assert 'id = "a"\nformat = "pdf"\nsha256 = ""' in text
    assert f'id = "b"\nformat = "html"\nsha256 = "{"f" * 64}"' in text


def test_pin_hashes_refuses_an_unknown_id() -> None:
    with pytest.raises(ValueError, match="could not pin zzz"):
        fetch_corpus.pin_hashes(MANIFEST, {"zzz": "f" * 64})


def test_a_changed_file_is_moved_aside_and_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "x.pdf").write_bytes(b"new content")
    monkeypatch.setattr(
        fetch_corpus, "load_manifest", lambda: [{"id": "x", "format": "pdf", "url": "https://h/x", "sha256": "0" * 64}]
    )
    assert fetch_corpus.main(["--raw", str(tmp_path)]) == 1
    assert (tmp_path / "x.pdf.mismatch").exists() and not (tmp_path / "x.pdf").exists()


def test_an_unpinned_file_fails_without_pin(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "x.html").write_bytes(b"<p>x</p>")
    monkeypatch.setattr(
        fetch_corpus, "load_manifest", lambda: [{"id": "x", "format": "html", "url": "https://h/x", "sha256": ""}]
    )
    assert fetch_corpus.main(["--raw", str(tmp_path)]) == 1


def test_a_matching_file_passes_without_network(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "x.pdf").write_bytes(b"same")
    digest = fetch_corpus.sha256_of(tmp_path / "x.pdf")
    monkeypatch.setattr(
        fetch_corpus, "load_manifest", lambda: [{"id": "x", "format": "pdf", "url": "https://h/x", "sha256": digest}]
    )
    assert fetch_corpus.main(["--raw", str(tmp_path)]) == 0


def test_only_https_is_fetched(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="only https"):
        fetch_corpus.download("file:///etc/passwd", tmp_path / "x")


def test_a_missing_file_would_need_the_network(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        fetch_corpus,
        "load_manifest",
        lambda: [{"id": "x", "format": "pdf", "url": "https://example.com/x", "sha256": "0" * 64}],
    )
    with pytest.raises(conftest.NetworkBlocked):  # the network guard stops the download
        fetch_corpus.main(["--raw", str(tmp_path)])
