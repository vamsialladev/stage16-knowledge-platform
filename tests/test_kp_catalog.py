from __future__ import annotations

from datetime import date

import pytest

from kplatform import catalog

TENANTS = catalog.load_tenants()


def entry(**overrides: object) -> dict:
    base = {
        "id": "x-doc",
        "path": "synthetic/x.md",
        "tenant": "tenant-a",
        "properties": ["beach-resort"],
        "roles": ["guest", "staff"],
        "classification": "public",
        "family": "x-family",
        "effective": "2026-01-01",
        "source": "stage16",
        "trust": "owned",
    }
    base.update(overrides)
    return base


def codes(raw: dict) -> list[str]:
    return [issue.code for issue in catalog.validate(raw, TENANTS)[1]]


def test_every_registered_catalogue_entry_is_valid() -> None:
    entries = catalog.load_entries()
    assert len(entries) == 29
    for raw in entries:
        meta, issues = catalog.validate(raw, TENANTS)
        assert issues == [] and meta is not None, raw["id"]


def test_a_valid_entry_becomes_typed_metadata() -> None:
    meta, issues = catalog.validate(entry(), TENANTS)
    assert issues == []
    assert meta == catalog.DocMeta(
        "x-doc",
        "tenant-a",
        ("beach-resort",),
        ("guest", "staff"),
        "public",
        "x-family",
        date(2026, 1, 1),
        "stage16",
        "owned",
        "synthetic/x.md",
    )


@pytest.mark.parametrize("field", ["tenant", "properties", "roles", "classification", "family", "effective", "trust"])
def test_a_missing_field_is_q3_and_never_defaulted(field: str) -> None:
    raw = entry()
    del raw[field]
    meta, issues = catalog.validate(raw, TENANTS)
    assert meta is None and [issue.code for issue in issues] == ["Q3_CATALOGUE"]
    assert field in issues[0].detail


@pytest.mark.parametrize(
    "overrides",
    [
        {"roles": ["guest", "admin"]},
        {"roles": "guest"},
        {"properties": ["lakeview-inn"]},
        {"properties": ["*", "beach-resort"]},
        {"tenant": "tenant-z"},
        {"classification": "secret"},
        {"trust": "maybe"},
        {"source": "somewhere"},
        {"effective": "01/02/2026"},
        {"properties": []},
    ],
)
def test_invalid_values_are_q3(overrides: dict) -> None:
    assert "Q3_CATALOGUE" in codes(entry(**overrides))


def test_public_tenant_on_a_non_public_document_is_q4() -> None:
    assert codes(entry(tenant="public", properties=["*"], classification="internal")) == ["Q4_PUBLIC_SCOPE"]


def test_star_means_every_property_of_the_tenant() -> None:
    assert codes(entry(properties=["*"])) == []


def test_source_file_for_public_and_hotel_documents() -> None:
    metas = {raw["id"]: catalog.validate(raw, TENANTS)[0] for raw in catalog.load_entries()}
    assert catalog.source_file(metas["ftc-fees-rule-faq"]).name == "ftc-fees-rule-faq.txt"
    assert catalog.source_file(metas["fda-food-code-2022"]).name == "fda-food-code-2022.pdf"
    assert catalog.source_file(metas["a-br-policies-2026"]).as_posix().endswith("beach-resort/policies.md")


def test_source_file_errors(tmp_path: object) -> None:
    meta, _ = catalog.validate(entry(source="public", tenant="public", properties=["*"], id="nope"), TENANTS)
    assert meta is not None
    with pytest.raises(FileNotFoundError, match="no stored file"):
        catalog.source_file(meta)
    meta, _ = catalog.validate(entry(path=None), TENANTS)
    assert meta is not None
    with pytest.raises(FileNotFoundError, match="no path"):
        catalog.source_file(meta)
