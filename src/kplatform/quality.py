"""Quality checks run on every ingest before anything is indexed (ADR 0009).

A failure quarantines the document with a reason code; nothing of it becomes searchable. Each check is a separate
function, so a planted bug can disable exactly one (ADR 0012). Catalogue checks (Q3, Q4) live in ``catalog.py``.

| Code | Check |
|---|---|
| Q1_NO_TEXT | a PDF with fewer than 200 characters per page on average (no text layer); other formats under 20 |
| Q2_ENCODING | more than 1% replacement or control characters |
| Q5_DUPLICATE | same content hash already indexed under another id |
| Q6_FAMILY_DATE | another version of the family has the same effective date |
| Q7_TOMBSTONED | content hash matches a forgotten document |
| Q8_SIZE | over the size limit or zero chunks after chunking |
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from typing import Protocol

from kplatform.catalog import DocMeta, Issue
from kplatform.parsers import Parsed

MIN_CHARS_PER_PAGE = 200  # PDFs: below this average there is no usable text layer
MIN_CHARS_OTHER = 20  # Markdown, text, HTML: empty or near-empty
MAX_BAD_CHAR_SHARE = 0.01
MAX_BYTES = 20 * 1024 * 1024
HIGH_PII_COUNT = 25
SHORT_SECTION_CHARS = 40


class IndexView(Protocol):
    """What the gate needs to know about what is already indexed."""

    def id_for_hash(self, content_hash: str) -> str | None: ...

    def family_dates(self, family: str) -> dict[str, date]: ...

    def is_tombstoned(self, content_hash: str) -> bool: ...


@dataclass(frozen=True)
class Candidate:
    meta: DocMeta
    parsed: Parsed
    content_hash: str
    size_bytes: int


@dataclass
class Outcome:
    issues: list[Issue] = field(default_factory=list)
    warnings: list[Issue] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not self.issues


def no_text(doc: Candidate, index: IndexView) -> Issue | None:
    chars = len(doc.parsed.text.strip())
    if doc.parsed.fmt == "pdf" and chars < MIN_CHARS_PER_PAGE * doc.parsed.pages:
        return Issue("Q1_NO_TEXT", f"{chars} characters over {doc.parsed.pages} page(s); no usable text layer")
    if chars < MIN_CHARS_OTHER:
        return Issue("Q1_NO_TEXT", f"{chars} characters of text")
    return None


def bad_encoding(doc: Candidate, index: IndexView) -> Issue | None:
    text = doc.parsed.text
    if not text:
        return None
    bad = sum(1 for char in text if char == "�" or (ord(char) < 32 and char not in "\n\r\t"))
    if bad / len(text) > MAX_BAD_CHAR_SHARE:
        return Issue("Q2_ENCODING", f"{bad} replacement or control characters in {len(text)}")
    return None


def duplicate(doc: Candidate, index: IndexView) -> Issue | None:
    owner = index.id_for_hash(doc.content_hash)
    if owner is not None and owner != doc.meta.id:
        return Issue("Q5_DUPLICATE", f"same content as {owner}")
    return None


def family_date(doc: Candidate, index: IndexView) -> Issue | None:
    for other, effective in index.family_dates(doc.meta.family).items():
        if other != doc.meta.id and effective == doc.meta.effective:
            return Issue("Q6_FAMILY_DATE", f"{other} in family {doc.meta.family} has the same effective date")
    return None


def tombstoned(doc: Candidate, index: IndexView) -> Issue | None:
    if index.is_tombstoned(doc.content_hash):
        return Issue("Q7_TOMBSTONED", "this content was forgotten; the data owner must lift the tombstone first")
    return None


def too_large(doc: Candidate, index: IndexView) -> Issue | None:
    if doc.size_bytes > MAX_BYTES:
        return Issue("Q8_SIZE", f"{doc.size_bytes:,} bytes is over the {MAX_BYTES:,}-byte limit")
    return None


CHECKS: tuple[Callable[[Candidate, IndexView], Issue | None], ...] = (
    no_text,
    bad_encoding,
    duplicate,
    family_date,
    tombstoned,
    too_large,
)


def check(doc: Candidate, index: IndexView) -> Outcome:
    outcome = Outcome()
    for run in CHECKS:
        issue = run(doc, index)
        if issue is not None:
            outcome.issues.append(issue)
    return outcome


def check_chunks(chunk_count: int) -> Issue | None:
    if chunk_count == 0:
        return Issue("Q8_SIZE", "zero chunks after chunking")
    return None


def warnings(pii_counts: dict[str, int], untrusted_chunks: int, short_sections: int) -> list[Issue]:
    found: list[Issue] = []
    if untrusted_chunks:
        found.append(Issue("W1_INSTRUCTIONS", f"{untrusted_chunks} chunk(s) carry instruction-like text"))
    total = sum(pii_counts.values())
    if total > HIGH_PII_COUNT:
        found.append(Issue("W2_HIGH_PII", f"{total} personal-data values redacted"))
    if short_sections:
        found.append(Issue("W3_SHORT_SECTIONS", f"{short_sections} chunk(s) under {SHORT_SECTION_CHARS} characters"))
    return found
