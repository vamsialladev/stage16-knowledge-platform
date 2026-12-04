from __future__ import annotations

from datetime import date

import pytest

from kplatform import catalog, quality
from kplatform.parsers import Parsed
from kplatform.registry import Registry

TENANTS = catalog.load_tenants()
META = catalog.validate(
    {
        "id": "x",
        "path": "x.md",
        "tenant": "tenant-a",
        "properties": ["*"],
        "roles": ["staff"],
        "classification": "internal",
        "family": "fam",
        "effective": "2026-05-01",
        "source": "stage16",
        "trust": "owned",
    },
    TENANTS,
)[0]
GOOD_TEXT = "The pool opens at 7:00 AM and closes at 10:00 PM. " * 10


class View(Registry):
    def __init__(self, owners: dict | None = None, families: dict | None = None, tombs: set | None = None) -> None:
        super().__init__()
        self._hash_owner.update(owners or {})
        self._families.update(families or {})
        self._tombstones.update(tombs or set())


def candidate(text: str = GOOD_TEXT, fmt: str = "markdown", pages: int = 1, size: int = 600) -> quality.Candidate:
    assert META is not None
    return quality.Candidate(META, Parsed(fmt, text, pages), "h" * 64, size)


def codes(doc: quality.Candidate, view: View | None = None) -> list[str]:
    return [issue.code for issue in quality.check(doc, view or View()).issues]


def test_a_good_document_passes_every_check() -> None:
    outcome = quality.check(candidate(), View())
    assert outcome.passed and outcome.issues == []


def test_q1_a_pdf_without_a_text_layer() -> None:
    assert codes(candidate("x" * 150, fmt="pdf", pages=1)) == ["Q1_NO_TEXT"]
    assert codes(candidate("x" * 900, fmt="pdf", pages=5)) == ["Q1_NO_TEXT"]
    assert codes(candidate("x" * 1000, fmt="pdf", pages=5)) == []


def test_q1_short_markdown_is_fine_unless_nearly_empty() -> None:
    assert codes(candidate("Pets: dogs welcome up to 40 lbs.")) == []
    assert codes(candidate("  hi  ")) == ["Q1_NO_TEXT"]


def test_q2_broken_encoding() -> None:
    assert codes(candidate(GOOD_TEXT + "�" * 20)) == ["Q2_ENCODING"]
    assert codes(candidate(GOOD_TEXT + "\x07" * 20)) == ["Q2_ENCODING"]
    assert codes(candidate(GOOD_TEXT + "�")) == []


def test_q5_same_content_under_another_id() -> None:
    assert codes(candidate(), View(owners={"h" * 64: "other-doc"})) == ["Q5_DUPLICATE"]
    assert codes(candidate(), View(owners={"h" * 64: "x"})) == []  # re-ingest of the same document


def test_q6_family_date_clash() -> None:
    assert codes(candidate(), View(families={"fam": {"older": date(2026, 5, 1)}})) == ["Q6_FAMILY_DATE"]
    assert codes(candidate(), View(families={"fam": {"older": date(2025, 5, 1)}})) == []


def test_q7_forgotten_content_cannot_come_back() -> None:
    assert codes(candidate(), View(tombs={"h" * 64})) == ["Q7_TOMBSTONED"]


def test_q8_size_limit_and_zero_chunks() -> None:
    assert codes(candidate(size=quality.MAX_BYTES + 1)) == ["Q8_SIZE"]
    issue = quality.check_chunks(0)
    assert issue is not None and issue.code == "Q8_SIZE"
    assert quality.check_chunks(3) is None


def test_every_failing_check_is_reported_not_just_the_first() -> None:
    doc = candidate("�" * 10, fmt="pdf", pages=2, size=quality.MAX_BYTES + 1)
    assert codes(doc, View(tombs={"h" * 64})) == ["Q1_NO_TEXT", "Q2_ENCODING", "Q7_TOMBSTONED", "Q8_SIZE"]


@pytest.mark.parametrize(
    ("pii", "untrusted", "short", "expected"),
    [
        ({}, 0, 0, []),
        ({}, 2, 0, ["W1_INSTRUCTIONS"]),
        ({"name": 30}, 0, 0, ["W2_HIGH_PII"]),
        ({}, 0, 1, ["W3_SHORT_SECTIONS"]),
    ],
)
def test_warnings(pii: dict, untrusted: int, short: int, expected: list[str]) -> None:
    assert [w.code for w in quality.warnings(pii, untrusted, short)] == expected
