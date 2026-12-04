"""Who may retrieve what (ADR 0004): deny by default.

A principal (tenant, property, role) may retrieve a chunk only when ALL hold:

* the chunk's tenant is the principal's tenant, or the chunk is ``public`` AND classified ``public``;
* the principal's property is listed, or the list is exactly ``["*"]``;
* the principal's role is listed (no hierarchy);
* the chunk's document is the current version of its family.

The rule exists twice on purpose. ``PREDICATE`` is SQL, applied inside both search legs so ranking only ever sees
permitted chunks. ``allowed`` is Python, the post-check run on the final list against the **documents** table (not the
access fields copied onto chunks). Scoring uses neither: ``eval/oracle.py`` decides leaks from the catalogue alone.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

ROLES = frozenset({"guest", "staff", "manager", "hr", "security"})


@dataclass(frozen=True)
class Principal:
    tenant: str
    property: str
    role: str

    def __post_init__(self) -> None:
        for field in ("tenant", "property", "role"):
            value = getattr(self, field)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"principal {field} is required")
        if self.role not in ROLES:
            raise ValueError(f"unknown role {self.role!r}")
        if self.property == "*":
            raise ValueError("a principal names one property, not '*'")


@dataclass(frozen=True)
class DocAccess:
    """The access fields of one stored document version."""

    tenant: str
    properties: tuple[str, ...]
    roles: tuple[str, ...]
    classification: str
    is_current: bool


# Used inside both legs as ``FROM chunks c WHERE <PREDICATE>``; parameters from ``sql_params``.
PREDICATE = (
    "c.is_current"
    " AND ((c.tenant <> 'public' AND c.tenant = %(p_tenant)s)"
    " OR (c.tenant = 'public' AND c.classification = 'public'))"
    " AND (c.properties = ARRAY['*']::text[] OR %(p_property)s = ANY(c.properties))"
    " AND %(p_role)s = ANY(c.roles)"
)


def sql_params(who: Principal) -> dict[str, str]:
    return {"p_tenant": who.tenant, "p_property": who.property, "p_role": who.role}


def allowed(doc: DocAccess | None, who: Principal) -> bool:
    """The post-check. A document that is missing (forgotten mid-query) is a denial."""
    if doc is None or not doc.is_current:
        return False
    if not doc.tenant or not doc.classification or not doc.properties or not doc.roles:
        return False
    if doc.tenant == "public":
        tenant_ok = doc.classification == "public"
    else:
        tenant_ok = doc.tenant == who.tenant
    property_ok = tuple(doc.properties) == ("*",) or who.property in doc.properties
    return tenant_ok and property_ok and who.role in doc.roles


def split_allowed(
    doc_ids: Sequence[str], documents: dict[str, DocAccess], who: Principal
) -> tuple[list[int], list[int]]:
    """Positions kept and positions removed by the post-check."""
    kept: list[int] = []
    removed: list[int] = []
    for position, doc_id in enumerate(doc_ids):
        (kept if allowed(documents.get(doc_id), who) else removed).append(position)
    return kept, removed
