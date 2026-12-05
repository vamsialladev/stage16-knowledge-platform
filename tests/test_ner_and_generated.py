from __future__ import annotations

import pytest

from eval import pii_generated
from kplatform import ner, pii
from scripts import pii_eval


def test_blocks_cover_the_text_exactly_and_cut_at_line_breaks() -> None:
    text = "\n".join(f"line {i} " + "x" * 40 for i in range(200))
    pieces = list(ner.blocks(text, size=500))
    assert "".join(piece for _, piece in pieces) == text
    assert all(len(piece) <= 500 for _, piece in pieces)
    assert all(piece.endswith("\n") for _, piece in pieces[:-1])
    assert all(text[offset : offset + len(piece)] == piece for offset, piece in pieces)


def test_a_block_without_line_breaks_is_cut_at_the_size() -> None:
    assert [len(piece) for _, piece in ner.blocks("x" * 1200, size=500)] == [500, 500, 200]


def test_generated_records_are_reproducible_and_synthetic() -> None:
    first, second = pii_generated.generate(50), pii_generated.generate(50)
    assert first == second
    assert pii_generated.generate(50, seed=17) != first
    for record in first:
        for value in record.values:
            assert value.value in record.text
            if value.kind == "email":
                assert value.value.endswith(".example")
            if value.kind == "phone":
                assert "555-01" in value.value
            if value.kind == "card":
                assert pii.luhn_ok(value.value.replace(" ", ""))


def test_rules_only_evaluation_reports_per_type() -> None:
    report = pii_eval.evaluate(32, use_ner=False, seed=17)  # the tuning set; seed 16 is scored only by CI's run
    assert report["mode"] == "rules" and report["records"] == 32
    assert report["per_type"]["email"]["caught"] == report["per_type"]["email"]["total"]
    first = report["per_type"]["first_name"]
    assert first["caught"] == first["total"]  # "<First> said ..." (handoff A50)
    names = report["per_type"]["name"]
    assert names["caught"] < names["total"]  # names with no cue at all still need the model
    assert 0 < report["recall"] < 1


@pytest.mark.skipif(not ner.available(), reason="needs spaCy and en_core_web_sm (CI only)")
def test_ner_finds_a_name_without_any_cue_word() -> None:
    # "thank" is not a cue word, so the rules alone leave this name. (The small model is not perfect: in CI run
    # 47423298644 it missed "Rosalind Pike" in "Yesterday Rosalind Pike fixed the boiler in the laundry." Recall
    # is measured on generated records by scripts/pii_eval.py, not asserted here.)
    text = "Please thank Valentina Okonkwo for staying late."
    assert "Valentina" in pii.redact(text).text
    assert pii.redact(text, ner.find_names).text == "Please thank [NAME] for staying late."


@pytest.mark.skipif(not ner.available(), reason="needs spaCy and en_core_web_sm (CI only)")
def test_ner_offsets_are_right_across_blocks(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ner, "BLOCK_CHARS", 60)
    text = "The pool opens at seven.\n" * 5 + "Please thank Valentina Okonkwo for staying late.\n"
    spans = ner.find_names(text)
    assert any(text[start:end] == "Valentina Okonkwo" for start, end in spans)
