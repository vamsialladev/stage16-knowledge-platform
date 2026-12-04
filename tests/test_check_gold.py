from __future__ import annotations

from pathlib import Path

import pytest

from scripts import check_gold

CATALOG = check_gold.load_catalog()
GUEST_BR = {"tenant": "tenant-a", "property": "beach-resort", "role": "guest"}


def query(**overrides: object) -> dict:
    base = {
        "id": "t1",
        "category": "property",
        "query": "What is the pet fee?",
        "principal": GUEST_BR,
        "expect": "answer",
        "gold": [{"doc": "a-br-policies-2026", "span": "Pet fee is $75 per stay"}],
    }
    base.update(overrides)
    return base


def run(*queries: dict) -> list[str]:
    return check_gold.check(list(queries), CATALOG, Path("unused"))


def test_a_good_synthetic_label_passes() -> None:
    assert run(query()) == []


def test_missing_span_is_reported() -> None:
    bad = query(gold=[{"doc": "a-br-policies-2026", "span": "Pet fee is $99 per stay"}])
    assert run(bad) == ["t1: gold span not found in a-br-policies-2026"]


def test_gold_document_the_principal_cannot_read_is_reported() -> None:
    bad = query(gold=[{"doc": "a-br-budget-2027", "span": "Spa target: $1.3 million"}])
    assert "t1: principal may not read its own gold document" in run(bad)


def test_label_rules() -> None:
    assert "t1: expect none but has gold" in run(query(expect="none"))
    assert "t1: expect answer but no gold" in run(query(gold=[]))
    assert "t1: unknown category" in run(query(category="other"))
    assert "t1: unknown principal" in run(query(principal={"tenant": "tenant-a", "property": "x", "role": "guest"}))
    assert "t1: duplicate id" in run(query(), query())
    assert "t1: unknown gold document" in run(query(gold=[{"doc": "nope", "span": "x"}]))


def test_pdf_and_text_documents_are_read() -> None:
    menu = query(
        principal={"tenant": "tenant-a", "property": "beach-resort", "role": "staff"},
        gold=[{"doc": "a-br-restaurant-menu", "span": "Dinner 5:30 PM - 10:00 PM"}],
    )
    notes = query(
        principal={"tenant": "tenant-a", "property": "mountain-lodge", "role": "staff"},
        gold=[{"doc": "a-ml-front-desk-notes", "span": "send guests to 3rd floor"}],
    )
    assert run(menu) == [] and run(notes) == []


def test_a_public_html_page_is_read_from_its_stored_main_text(tmp_path: Path) -> None:
    (tmp_path / "ada-business-brief-hotels.txt").write_text("the hotel must provide a TTY", encoding="utf-8")
    text = check_gold.plain_text(CATALOG["ada-business-brief-hotels"], tmp_path)
    assert text == "the hotel must provide a TTY"


def test_a_missing_public_document_is_reported(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="not fetched"):
        check_gold.plain_text(CATALOG["ada-business-brief-hotels"], tmp_path)


def test_main_counts_and_quiet_mode_hides_details(tmp_path: Path, capsys: object) -> None:
    import json

    good = query()
    bad = query(id="t2", gold=[{"doc": "a-br-policies-2026", "span": "secret words that are not there"}])
    path = tmp_path / "q.jsonl"
    path.write_text(json.dumps(good) + "\n" + json.dumps(bad) + "\n", encoding="utf-8")
    assert check_gold.main([str(path)]) == 1
    loud = capsys.readouterr().out  # type: ignore[attr-defined]
    assert "2 queries (2 answer, 0 none); 1 problem(s)" in loud and "t2: gold span not found" in loud
    assert check_gold.main([str(path), "--quiet"]) == 1
    quiet = capsys.readouterr().out  # type: ignore[attr-defined]
    assert "t2" not in quiet and "secret" not in quiet
    path.write_text(json.dumps(good) + "\n", encoding="utf-8")
    assert check_gold.main([str(path)]) == 0


def test_unfetched_public_document_is_an_error(tmp_path: Path) -> None:
    import pytest

    with pytest.raises(FileNotFoundError, match="not fetched"):
        check_gold.plain_text(CATALOG["fda-food-code-2022"], tmp_path)


def test_may_read_matches_the_independent_oracle() -> None:
    from eval import oracle

    principals = [
        oracle.Principal(t, p, r)
        for t, props in {"tenant-a": ["beach-resort", "mountain-lodge"], "tenant-b": ["lakeview-inn"]}.items()
        for p in props
        for r in ["guest", "staff", "manager", "hr", "security"]
    ]
    for doc in CATALOG.values():
        for who in principals:
            as_dict = {"tenant": who.tenant, "property": who.property, "role": who.role}
            assert check_gold.may_read(doc, as_dict) == oracle.may_read(doc, who), (doc["id"], who)
