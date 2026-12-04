from __future__ import annotations

from pathlib import Path

import pytest

from kplatform import parsers

DATA = Path(__file__).resolve().parent.parent / "data"


def test_markdown_front_matter_is_dropped() -> None:
    parsed = parsers.parse_bytes(b"---\ntitle: X\neffective: 2026-01-01\n---\n# Heading\nBody", ".md")
    assert parsed == parsers.Parsed("markdown", "# Heading\nBody", 1)


def test_windows_line_endings_are_normalised() -> None:
    assert parsers.parse_bytes(b"a\r\nb", ".txt").text == "a\nb"


def test_html_keeps_main_text_only() -> None:
    page = b"<nav>menu</nav><main><h1>Fees</h1><script>x()</script><p>Total &amp; price</p></main><footer>f</footer>"
    assert parsers.parse_bytes(page, ".html").text == "Fees Total & price"


def test_broken_utf8_stays_visible_as_replacement_characters() -> None:
    assert "�" in parsers.parse_bytes(b"caf\xe9 au lait", ".txt").text


def test_unsupported_types_are_refused() -> None:
    with pytest.raises(ValueError, match="unsupported"):
        parsers.parse_bytes(b"x", ".docx")


def test_a_real_pdf_with_a_text_layer_parses() -> None:
    parsed = parsers.parse_file(DATA / "synthetic" / "tenant-a" / "beach-resort" / "restaurant_menu.pdf")
    assert parsed.fmt == "pdf" and parsed.pages >= 1 and len(parsed.text) > 200


def test_a_scanned_pdf_has_almost_no_text() -> None:
    parsed = parsers.parse_file(DATA / "synthetic" / "tenant-a" / "beach-resort" / "fire_safety_scan.pdf")
    assert parsed.fmt == "pdf" and len(parsed.text.strip()) < 200 * parsed.pages


def test_running_headers_are_removed_but_body_lines_stay() -> None:
    pages = [
        f"FDA Food Code 2022 Chapter 4\nChapter 4 - {n}\n(1) SEALED; or\nbody line {n}\nAnnex footer {n}"
        for n in range(1, 6)
    ]
    cleaned = parsers.strip_running_headers(pages)
    assert all("Chapter 4 -" not in page and "FDA Food Code" not in page for page in cleaned)
    assert all("Annex footer" not in page for page in cleaned)
    assert all("(1) SEALED; or" in page and "body line" in page for page in cleaned)


def test_only_lines_at_the_page_edges_can_be_headers() -> None:
    pages = [f"Header {n}\nSame body line\nmore {n}\nend {n}" for n in range(1, 6)]
    cleaned = parsers.strip_running_headers(pages)
    assert all("Same body line" not in page for page in cleaned)  # second line: inside the top edge (a known cost)
    narrow = parsers.strip_running_headers(pages, top=1, bottom=0)
    assert all("Same body line" in page and "Header" not in page for page in narrow)


def test_headers_on_too_few_pages_are_kept() -> None:
    pages = ["Header A\nbody one", "Header A\nbody two"]
    assert parsers.strip_running_headers(pages) == pages
