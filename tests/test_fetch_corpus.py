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
    (tmp_path / "x.txt").write_bytes(b"x")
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


def test_html_is_stored_as_main_text_so_render_ids_and_tokens_do_not_change_it() -> None:
    one = b'<nav>menu</nav><main><div class="js-view-dom-id-aaa">Fee &amp; total</div></main>'
    two = b'<script>{"theme_token":"abc"}</script><main><div class="js-view-dom-id-bbb">Fee  &amp;\n total</div></main>'
    assert fetch_corpus.stored_bytes("html", one) == fetch_corpus.stored_bytes("html", two) == b"Fee & total"
    changed = b"<main><div>Fee changed</div></main>"
    assert fetch_corpus.stored_bytes("html", changed) != fetch_corpus.stored_bytes("html", one)


def test_html_is_stored_under_a_txt_name() -> None:
    assert fetch_corpus.local_path({"id": "p", "format": "html"}, Path("raw")) == Path("raw") / "p.txt"


def test_html_without_main_uses_the_whole_page_minus_scripts() -> None:
    assert fetch_corpus.html_main_text("<p>a</p><script>var b;</script><style>c{}</style><p>d</p>") == "a d"


def test_pdf_is_stored_as_its_bytes() -> None:
    assert fetch_corpus.stored_bytes("pdf", b"%PDF-1.7 bytes") == b"%PDF-1.7 bytes"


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
