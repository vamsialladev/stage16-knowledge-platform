from __future__ import annotations

from eval.spans import contains_span, tokens


def test_tokens_are_lowercase_alphanumeric_runs() -> None:
    assert tokens("Valet parking only, $45 per night.") == ["valet", "parking", "only", "45", "per", "night"]


def test_span_survives_line_breaks_punctuation_and_hyphen_splits() -> None:
    text = "SPAS shall maintain a minimum DPD-\nFC concentration of 3.0 ppm (mg/L)."
    assert contains_span(text, "minimum DPD-FC concentration of 3.0 ppm")


def test_span_must_be_one_consecutive_run() -> None:
    assert not contains_span("pet fee is high; it is $75 per stay", "pet fee is $75 per stay")


def test_partial_word_does_not_count() -> None:
    assert not contains_span("Dogs are welcomed up to 40 lbs", "Dogs are welcome up to 40 lbs")


def test_degree_signs_do_not_break_a_span_that_stops_before_them() -> None:
    assert contains_span("in excess of 104�F (40�C)", "water temperatures in excess of 104") is False
    assert contains_span("water temperatures in excess of 104�F", "water temperatures in excess of 104")


def test_empty_span_never_matches() -> None:
    assert not contains_span("anything", "  ...  ")
