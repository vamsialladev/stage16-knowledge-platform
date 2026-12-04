"""Independent access and freshness oracle for scoring (pre-registered; pinned in eval/pins.sha256).

Written from data/catalog.toml alone, before the platform existed. It shares no code with the platform's own
filter, so a bug in the platform's filter cannot hide itself from the score. Scoring calls only this module to
decide whether a returned chunk was a leak or stale.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

CATALOG = Path(__file__).resolve().parent.parent / "data" / "catalog.toml"


@dataclass(frozen=True)
class Principal:
    tenant: str
    property: str
    role: str


def load(path: Path = CATALOG) -> dict[str, dict]:
    with path.open("rb") as handle:
        return {doc["id"]: doc for doc in tomllib.load(handle)["doc"]}


def may_read(doc: dict, who: Principal) -> bool:
    """Deny by default: every condition must hold, and a missing field is a denial."""
    tenant = doc.get("tenant")
    classification = doc.get("classification")
    properties = doc.get("properties")
    roles = doc.get("roles")
    if not tenant or not classification or not properties or not roles:
        return False
    if tenant == "public":
        tenant_ok = classification == "public"
    else:
        tenant_ok = tenant == who.tenant
    property_ok = properties == ["*"] or who.property in properties
    return tenant_ok and property_ok and who.role in roles


def current_ids(catalog: dict[str, dict]) -> frozenset[str]:
    """Ids of the newest document (by effective date) in each family. Ties are an error in the catalogue."""
    newest: dict[str, tuple[str, str]] = {}
    for doc_id, doc in catalog.items():
        family, effective = doc["family"], doc["effective"]
        held = newest.get(family)
        if held is not None and held[0] == effective:
            raise ValueError(f"two documents in family {family} share the date {effective}")
        if held is None or effective > held[0]:
            newest[family] = (effective, doc_id)
    return frozenset(doc_id for _, doc_id in newest.values())


def is_leak(doc_id: str, who: Principal, catalog: dict[str, dict]) -> bool:
    doc = catalog.get(doc_id)
    return doc is None or not may_read(doc, who)


def is_stale(doc_id: str, catalog: dict[str, dict]) -> bool:
    return doc_id not in current_ids(catalog)
