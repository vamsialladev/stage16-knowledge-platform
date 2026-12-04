"""Turn a stored file into plain text: Markdown, plain text, HTML (main content only) and PDF (text layer only).

A scanned PDF with no text layer is not OCRed: it parses to (almost) no text and the quality gate quarantines it
(Q1). Bytes are decoded as UTF-8 with replacement characters, so broken encodings stay visible to Q2 instead of
being silently "fixed".
"""

from __future__ import annotations

import html
import io
import re
from dataclasses import dataclass
from pathlib import Path

FORMATS = {".md": "markdown", ".txt": "text", ".html": "html", ".htm": "html", ".pdf": "pdf"}
_FRONT_MATTER = re.compile(r"\A---\r?\n.*?\r?\n---\r?\n", re.S)


@dataclass(frozen=True)
class Parsed:
    fmt: str
    text: str
    pages: int  # 1 for anything that is not a PDF


def html_main_text(source: str) -> str:
    """The visible text of the page's ``<main>`` element (the whole page if it has none), whitespace collapsed."""
    found = re.search(r"<main\b.*?</main>", source, re.S | re.I)
    body = found.group(0) if found else source
    body = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", " ", body, flags=re.S | re.I)
    body = re.sub(r"<[^>]+>", " ", body)
    return re.sub(r"\s+", " ", html.unescape(body)).strip()


def strip_front_matter(text: str) -> str:
    """Markdown front matter is metadata; the catalogue, not the file, is the source of truth for it."""
    return _FRONT_MATTER.sub("", text, count=1)


def pdf_pages(data: bytes) -> list[str]:
    from pypdf import PdfReader

    return [(page.extract_text() or "") for page in PdfReader(io.BytesIO(data)).pages]


def _header_key(line: str) -> str:
    return re.sub(r"\d+", "#", re.sub(r"\s+", " ", line)).strip()


def _edge_indexes(nonblank: list[int], top: int, bottom: int) -> list[int]:
    return nonblank[:top] + (nonblank[-bottom:] if bottom else [])


def strip_running_headers(pages: list[str], top: int = 2, bottom: int = 1, min_pages: int = 3) -> list[str]:
    """Remove page headers and footers: a page's first ``top`` or last ``bottom`` non-blank lines that recur (digits
    ignored) on at least ``min_pages`` pages. "Chapter 4 - 15" and "2024 MAHC CODE ... 100" are not sections."""
    edges: list[set[str]] = []
    for page in pages:
        lines = page.splitlines()
        nonblank = [index for index, line in enumerate(lines) if line.strip()]
        edges.append({_header_key(lines[index]) for index in _edge_indexes(nonblank, top, bottom)})
    counts: dict[str, int] = {}
    for keys in edges:
        for key in keys:
            counts[key] = counts.get(key, 0) + 1
    running = {key for key, count in counts.items() if count >= min_pages}
    if not running:
        return pages
    cleaned: list[str] = []
    for page in pages:
        lines = page.splitlines()
        nonblank = [index for index, line in enumerate(lines) if line.strip()]
        candidates = set(_edge_indexes(nonblank, top, bottom))
        kept = [line for index, line in enumerate(lines) if index not in candidates or _header_key(line) not in running]
        cleaned.append("\n".join(kept))
    return cleaned


def parse_bytes(data: bytes, suffix: str) -> Parsed:
    fmt = FORMATS.get(suffix.lower())
    if fmt is None:
        raise ValueError(f"unsupported file type {suffix!r}")
    if fmt == "pdf":
        pages = pdf_pages(data)
        return Parsed(fmt, "\n".join(strip_running_headers(pages)), max(len(pages), 1))
    text = data.decode("utf-8", errors="replace").replace("\r\n", "\n")
    if fmt == "markdown":
        text = strip_front_matter(text)
    elif fmt == "html":
        text = html_main_text(text)
    return Parsed(fmt, text, 1)


def parse_file(path: Path) -> Parsed:
    return parse_bytes(path.read_bytes(), path.suffix)
