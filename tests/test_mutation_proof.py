from __future__ import annotations

from pathlib import Path

import pytest

from scripts import mutation_proof

ROOT = Path(__file__).resolve().parent.parent


def test_every_planted_bug_matches_its_file_exactly_once() -> None:
    mutations = mutation_proof.load_mutations()
    assert len(mutations) >= 19
    for mutation in mutations:
        source = (ROOT / mutation.file).read_text(encoding="utf-8")
        assert mutation_proof.mutate(source, mutation) != source
        for test in mutation.tests:
            assert (ROOT / test.split("::")[0]).exists(), test


def test_mutate_refuses_ambiguous_or_empty_bugs() -> None:
    bug = mutation_proof.Mutation("g", "b", "f.py", "x", "y", ("t",))
    with pytest.raises(ValueError, match="exactly one"):
        mutation_proof.mutate("x x", bug)
    with pytest.raises(ValueError, match="changes nothing"):
        mutation_proof.mutate("x", mutation_proof.Mutation("g", "b", "f.py", "x", "x", ("t",)))


@pytest.mark.parametrize(("code", "result"), [(1, "killed"), (0, "survived"), (2, "invalid"), (124, "invalid")])
def test_classify(code: int, result: str) -> None:
    assert mutation_proof.classify(code) == result


def test_first_failure_and_render() -> None:
    assert mutation_proof.first_failure("x\nFAILED tests/a.py::t - boom\n") == "FAILED tests/a.py::t"
    outcome = mutation_proof.Outcome("G", "bug", "f.py", ("t",), "killed", 1, "FAILED tests/a.py::t")
    report = mutation_proof.render([outcome], True)
    assert "caught: **1 of 1**" in report and "`tests/a.py::t`" in report
