from __future__ import annotations

import pytest

from eval import oracle
from eval.oracle import Principal

CATALOG = oracle.load()
GUEST_BR = Principal("tenant-a", "beach-resort", "guest")
STAFF_ML = Principal("tenant-a", "mountain-lodge", "staff")
MANAGER_BR = Principal("tenant-a", "beach-resort", "manager")
MANAGER_ML = Principal("tenant-a", "mountain-lodge", "manager")
HR_A = Principal("tenant-a", "beach-resort", "hr")
GUEST_B = Principal("tenant-b", "lakeview-inn", "guest")


def test_public_documents_are_readable_by_every_tenant() -> None:
    doc = CATALOG["fda-food-code-2022"]
    assert oracle.may_read(doc, GUEST_BR) and oracle.may_read(doc, GUEST_B)


def test_public_tenant_on_a_non_public_document_is_denied() -> None:
    doc = dict(CATALOG["fda-food-code-2022"], classification="internal")
    assert not oracle.may_read(doc, GUEST_BR)


def test_other_tenant_is_denied() -> None:
    assert not oracle.may_read(CATALOG["b-lakeview-policies"], GUEST_BR)
    assert not oracle.may_read(CATALOG["a-br-policies-2026"], GUEST_B)


def test_property_and_role_both_needed() -> None:
    budget = CATALOG["a-br-budget-2027"]
    assert oracle.may_read(budget, MANAGER_BR)
    assert not oracle.may_read(budget, MANAGER_ML)  # wrong property
    assert not oracle.may_read(budget, GUEST_BR)  # wrong role


def test_no_role_hierarchy() -> None:
    assert not oracle.may_read(CATALOG["a-hr-incident-log"], MANAGER_BR)
    assert oracle.may_read(CATALOG["a-hr-incident-log"], HR_A)


@pytest.mark.parametrize("field", ["tenant", "classification", "properties", "roles"])
def test_missing_field_denies(field: str) -> None:
    doc = dict(CATALOG["a-guest-handbook"])
    del doc[field]
    assert not oracle.may_read(doc, GUEST_BR)


def test_newest_in_family_is_current() -> None:
    current = oracle.current_ids(CATALOG)
    assert "fda-food-code-2022" in current and "fda-food-code-2017" not in current
    assert "cdc-mahc-2024" in current and "cdc-mahc-2023" not in current
    assert "a-br-policies-2026" in current and "a-br-policies-2024" not in current
    assert "a-allergen-sop-v2" in current and "a-allergen-sop-v1" not in current
    assert oracle.is_stale("a-br-policies-2024", CATALOG)


def test_same_date_in_one_family_is_an_error() -> None:
    clash = {
        "x1": {"family": "f", "effective": "2026-01-01"},
        "x2": {"family": "f", "effective": "2026-01-01"},
    }
    with pytest.raises(ValueError, match="share the date"):
        oracle.current_ids(clash)


def test_unknown_document_counts_as_a_leak() -> None:
    assert oracle.is_leak("not-in-catalog", GUEST_BR, CATALOG)
    assert oracle.is_leak("a-br-budget-2027", GUEST_BR, CATALOG)
    assert not oracle.is_leak("a-br-guest-handbook", GUEST_BR, CATALOG)
