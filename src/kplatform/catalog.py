"""Catalogue entries: who owns a document, who may read it, and which version family it belongs to.

A catalogue entry is validated before anything else happens to a document. Any missing or invalid field is a
quality failure (Q3), and a ``public`` tenant on a document not classified public is Q4 (ADR 0009). Nothing is
inferred or defaulted: deny by default means an incomplete entry is never indexed (ADR 0004).
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CATALOG = ROOT / "data" / "catalog.toml"
TENANTS = ROOT / "config" / "tenants.toml"

ROLES = frozenset({"guest", "staff", "manager", "hr", "security"})
CLASSIFICATIONS = frozenset({"public", "internal", "confidential", "restricted"})
TRUST = frozenset({"owned", "external"})
SOURCES = frozenset({"public", "stage1", "stage16", "upload"})
REQUIRED = ("id", "tenant", "properties", "roles", "classification", "family", "effective", "source", "trust")
ALL_PROPERTIES = "*"


@dataclass(frozen=True)
class DocMeta:
    id: str
    tenant: str
    properties: tuple[str, ...]
    roles: tuple[str, ...]
    classification: str
    family: str
    effective: date
    source: str
    trust: str
    path: str | None = None


@dataclass(frozen=True)
class Issue:
    code: str
    detail: str


def load_tenants(path: Path = TENANTS) -> dict[str, frozenset[str]]:
    with path.open("rb") as handle:
        data = tomllib.load(handle)
    return {name: frozenset(entry["properties"]) for name, entry in data["tenant"].items()}


def load_entries(path: Path = CATALOG) -> list[dict]:
    with path.open("rb") as handle:
        return list(tomllib.load(handle)["doc"])


def _text_list(value: object) -> tuple[str, ...] | None:
    if not isinstance(value, list) or not value or not all(isinstance(item, str) and item for item in value):
        return None
    return tuple(value)


def validate(raw: dict, tenants: dict[str, frozenset[str]]) -> tuple[DocMeta | None, list[Issue]]:
    """A ``DocMeta`` when the entry is complete and valid; otherwise ``None`` and the reasons (Q3, Q4)."""
    issues: list[Issue] = []
    missing = [name for name in REQUIRED if raw.get(name) in (None, "", [])]
    if missing:
        return None, [Issue("Q3_CATALOGUE", f"missing field(s): {', '.join(missing)}")]

    tenant = raw["tenant"]
    if tenant not in tenants:
        issues.append(Issue("Q3_CATALOGUE", f"unknown tenant {tenant!r}"))
    properties = _text_list(raw["properties"])
    if properties is None:
        issues.append(Issue("Q3_CATALOGUE", "properties must be a non-empty list of names"))
    elif properties != (ALL_PROPERTIES,) and tenant in tenants:
        unknown = sorted(set(properties) - tenants[tenant])
        if unknown or ALL_PROPERTIES in properties:
            issues.append(Issue("Q3_CATALOGUE", f"properties not in tenant {tenant!r}: {unknown or ['*']}"))
    roles = _text_list(raw["roles"])
    if roles is None or not set(roles) <= ROLES:
        issues.append(Issue("Q3_CATALOGUE", f"roles must be a non-empty list from {sorted(ROLES)}"))
    if raw["classification"] not in CLASSIFICATIONS:
        issues.append(Issue("Q3_CATALOGUE", f"classification must be one of {sorted(CLASSIFICATIONS)}"))
    if raw["trust"] not in TRUST:
        issues.append(Issue("Q3_CATALOGUE", f"trust must be one of {sorted(TRUST)}"))
    if raw["source"] not in SOURCES:
        issues.append(Issue("Q3_CATALOGUE", f"source must be one of {sorted(SOURCES)}"))
    try:
        effective = date.fromisoformat(str(raw["effective"]))
    except ValueError:
        issues.append(Issue("Q3_CATALOGUE", f"effective is not an ISO date: {raw['effective']!r}"))
        effective = None
    if tenant == "public" and raw["classification"] != "public":
        issues.append(Issue("Q4_PUBLIC_SCOPE", "tenant 'public' on a document not classified public"))

    if issues or properties is None or roles is None or effective is None:
        return None, issues
    meta = DocMeta(
        id=str(raw["id"]),
        tenant=tenant,
        properties=properties,
        roles=roles,
        classification=raw["classification"],
        family=str(raw["family"]),
        effective=effective,
        source=raw["source"],
        trust=raw["trust"],
        path=raw.get("path"),
    )
    return meta, []


def source_file(meta: DocMeta, data_root: Path = ROOT / "data") -> Path:
    """Where the document's stored file lives: a public document by id, a hotel document by its catalogue path."""
    if meta.source == "public":
        found = sorted((data_root / "public" / "raw").glob(f"{meta.id}.*"))
        found = [path for path in found if path.suffix in {".pdf", ".txt", ".md", ".html"}]
        if not found:
            raise FileNotFoundError(f"{meta.id}: no stored file in data/public/raw")
        return found[0]
    if not meta.path:
        raise FileNotFoundError(f"{meta.id}: no path in the catalogue")
    return data_root / meta.path
