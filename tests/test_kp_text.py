from __future__ import annotations

import pytest

from kplatform import text


def test_compounds_are_split_and_joined_so_checkout_matches_check_out() -> None:
    assert text.terms("Late check-out") == ["late", "check", "out", "checkout"]
    assert "checkout" in text.terms("checkout time")


def test_accents_are_folded_and_case_lowered() -> None:
    assert text.terms("Café RÉSUMÉ") == ["cafe", "resume"]


def test_stop_words_are_dropped_and_apostrophes_joined() -> None:
    assert text.terms("What is the guest's fee?") == ["guest", "fee"]


@pytest.mark.parametrize(
    ("word", "stem"),
    [
        ("policies", "policy"),
        ("dogs", "dog"),
        ("boxes", "box"),
        ("glasses", "glass"),
        ("pass", "pass"),
        ("status", "status"),
        ("analysis", "analysis"),
        ("2022", "2022"),
        ("its", "its"),
    ],
)
def test_plural_folding(word: str, stem: str) -> None:
    assert text.stem(word) == stem


def test_numbers_and_section_codes_survive() -> None:
    assert text.terms("3-501.14 Cooling at 57oC") == ["3", "501", "3501", "14", "cooling", "57oc"]


def test_term_counts() -> None:
    assert text.term_counts("pool pool spa")["pool"] == 2
