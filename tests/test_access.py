from __future__ import annotations

import pytest

from eval import oracle
from kplatform import access
from kplatform.access import DocAccess, Principal

CATALOG = oracle.load()
CURRENT = oracle.current_ids(CATALOG)
PRINCIPALS = [
    Principal(tenant, prop, role)
    for tenant, prop in [
        ("tenant-a", "beach-resort"),
        ("tenant-a", "mountain-lodge"),
        ("tenant-b", "lakeview-inn"),
        ("tenant-b", "beach-resort"),  # a property name another tenant uses
        ("public", "beach-resort"),
    ]
    for role in sorted(access.ROLES)
]


def as_access(doc: dict, is_current: bool) -> DocAccess:
    return DocAccess(doc["tenant"], tuple(doc["properties"]), tuple(doc["roles"]), doc["classification"], is_current)


@pytest.mark.parametrize("who", PRINCIPALS, ids=lambda p: f"{p.tenant}/{p.property}/{p.role}")
def test_the_post_check_agrees_with_the_independent_oracle_on_every_document(who: Principal) -> None:
    for doc_id, doc in CATALOG.items():
        expected = oracle.may_read(doc, oracle.Principal(who.tenant, who.property, who.role)) and doc_id in CURRENT
        assert access.allowed(as_access(doc, doc_id in CURRENT), who) is expected, doc_id


def test_deny_by_default_cases() -> None:
    who = Principal("tenant-a", "beach-resort", "staff")
    assert not access.allowed(None, who)
    assert not access.allowed(DocAccess("tenant-a", ("beach-resort",), (), "internal", True), who)
    assert not access.allowed(DocAccess("tenant-a", (), ("staff",), "internal", True), who)
    assert not access.allowed(DocAccess("", ("*",), ("staff",), "internal", True), who)
    assert not access.allowed(
        DocAccess("public", ("*",), ("staff",), "internal", True), who
    )  # public tenant, not public
    assert not access.allowed(DocAccess("tenant-a", ("*",), ("staff",), "internal", False), who)  # superseded
    assert not access.allowed(DocAccess("tenant-a", ("*", "x"), ("staff",), "internal", True), Principal(
        "tenant-a", "mountain-lodge", "staff"
    ))  # fmt: skip
    assert access.allowed(DocAccess("tenant-a", ("*",), ("staff",), "internal", True), who)


def test_principal_validation() -> None:
    with pytest.raises(ValueError):
        Principal("", "beach-resort", "staff")
    with pytest.raises(ValueError):
        Principal("tenant-a", "*", "staff")
    with pytest.raises(ValueError):
        Principal("tenant-a", "beach-resort", "admin")


def test_split_allowed_reports_positions() -> None:
    who = Principal("tenant-a", "beach-resort", "guest")
    docs = {
        "open": DocAccess("tenant-a", ("*",), ("guest",), "public", True),
        "closed": DocAccess("tenant-a", ("*",), ("hr",), "confidential", True),
    }
    assert access.split_allowed(["open", "closed", "gone", "open"], docs, who) == ([0, 3], [1, 2])


def test_sql_parameters_carry_only_the_principal() -> None:
    who = Principal("tenant-b", "lakeview-inn", "hr")
    assert access.sql_params(who) == {"p_tenant": "tenant-b", "p_property": "lakeview-inn", "p_role": "hr"}
    for name in access.sql_params(who):
        assert f"%({name})s" in access.PREDICATE
