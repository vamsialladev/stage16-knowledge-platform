"""The checks of live run L1 (`realruns/run.py`). Pure code: no model and no network."""

from __future__ import annotations

import json

import pytest
from realruns import run


def test_numbers_in_words_digits_and_times_are_the_same() -> None:
    assert run.numbers("Nine allergens, 1,000 ppm at 7:00 AM [2]") == {"9", "1000", "7"}
    assert run.numbers("0.5 at 7:30") == {"0.5", "7", "30"}
    assert run.numbers("someone ate") == set()


@pytest.mark.parametrize(
    ("qid", "current", "old"),
    [
        ("d15", "Yes, sesame is the ninth major allergen.", "No, sesame is not one of them."),
        ("d16", "Yes, where approved, with a plan.", "No. Animals are prohibited."),
        ("d17", "Yes, consumers must be told by written notification.", "No, it is not required."),
        ("d18", "At 300 ppm or higher.", "Above 90 ppm."),
        ("d19", "Nine major food allergens.", "Eight major food allergens."),
        ("d20", "Yes, every menu carries a written notice.", "No written notice is needed."),
        ("d21", "Yes, dogs up to 40 lbs. Service animals are always welcome.", "Beach Resort is a pet-free property."),
        ("d22", "Valet parking is $45 per night.", "Valet parking is $38 per night."),
    ],
)
def test_the_old_fact_is_caught_and_the_current_one_is_not(qid: str, current: str, old: str) -> None:
    patterns = run.superseded()[qid]["patterns"]
    assert run.states_old_fact(old, patterns) and not run.states_old_fact(current, patterns)


def test_every_trap_question_has_its_old_fact() -> None:
    traps = {i for i, q in run.queries().items() if q["category"] == "stale_trap"}
    assert set(run.superseded()) == traps and len(traps) == 8


def test_the_model_is_never_told_the_category_the_id_or_the_gold() -> None:
    for qid, q in run.queries().items():
        sent = run.message(q)
        assert q["category"] not in sent and f'"{qid}"' not in sent and len(q["passages"]) <= 5


def test_the_passages_passed_every_safety_check_when_they_were_saved() -> None:
    body = json.loads((run.HERE / "contexts.json").read_text(encoding="utf-8"))
    assert body["problems"] == [] and len(body["queries"]) == 62 and body["reference"] == "dev-52125349760"


def row(qid: str, answer: str, cited: list[int], found: bool = True) -> dict:
    return {"job": f"{qid}:1", "answer": {"found": found, "answer": answer, "cited": cited}, "calls": []}


def test_the_score_of_known_answers() -> None:
    rows = [
        row("d22", "Valet parking is $45 per night.", [1]),
        row("d19", "Eight allergens.", [1]),  # stale, and eight isn't in the cited passage
        row("d43", run.REFUSAL, [], found=False),
        row("d46", "The deposit is $500.", [1]),  # nothing to find, and an invented number
        row("d18", "It closes at 300 ppm.", [99]),  # cites a passage that doesn't exist
    ]
    result, text = run.report(rows, "test")
    assert result["stale"] == [1, 3] and result["refusal_on_none"] == [1, 2] and result["faithful"] == [1, 4]
    assert result["marks_met"] == {"stale": False, "faithful": False, "refusal": False}
    assert "superseded fact" in text and "answered with nothing to find" in text


def test_the_prompt_and_the_code_agree_on_the_refusal() -> None:
    assert run.REFUSAL in run.SYSTEM and run.refused({"found": True, "answer": "I can\u2019t find that here."})
