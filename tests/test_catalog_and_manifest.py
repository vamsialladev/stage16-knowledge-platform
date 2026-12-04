"""The registered data files are consistent: every document has an access rule, files exist, families are sane."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

from eval import oracle
from scripts import fetch_corpus

ROOT = Path(__file__).resolve().parent.parent
CATALOG = oracle.load()
ROLES = {"guest", "staff", "manager", "hr", "security"}
FIELDS = {"id", "tenant", "properties", "roles", "classification", "family", "effective", "source", "trust"}


def test_every_catalogue_entry_has_every_field_and_known_values() -> None:
    for doc_id, doc in CATALOG.items():
        assert FIELDS <= set(doc), doc_id
        assert set(doc["roles"]) <= ROLES, doc_id
        assert doc["classification"] in {"public", "internal", "confidential", "restricted"}, doc_id
        assert doc["trust"] in {"owned", "external"}, doc_id
        assert doc["source"] in {"public", "stage1", "stage16"}, doc_id


def test_public_tenant_only_on_public_documents() -> None:
    for doc in CATALOG.values():
        if doc["tenant"] == "public":
            assert doc["classification"] == "public"
            assert doc["source"] == "public"


def test_synthetic_files_exist_and_are_labelled() -> None:
    for doc in CATALOG.values():
        if doc["source"] == "public":
            continue
        path = ROOT / "data" / doc["path"]
        assert path.is_file(), doc["path"]
        if doc["source"] == "stage16":
            assert "SYNTHETIC DATA" in path.read_text(encoding="utf-8"), doc["path"]


def test_every_synthetic_file_is_in_the_catalogue() -> None:
    listed = {doc["path"] for doc in CATALOG.values() if "path" in doc}
    on_disk = {p.relative_to(ROOT / "data").as_posix() for p in (ROOT / "data" / "synthetic").rglob("*") if p.is_file()}
    assert on_disk == listed


def test_public_documents_match_the_manifest_and_are_pinned() -> None:
    manifest = {doc["id"]: doc for doc in fetch_corpus.load_manifest()}
    public = {doc_id for doc_id, doc in CATALOG.items() if doc["source"] == "public"}
    assert public == set(manifest)
    for doc_id in public:
        assert len(manifest[doc_id]["sha256"]) == 64
        assert manifest[doc_id]["effective"] == CATALOG[doc_id]["effective"]
        assert manifest[doc_id]["url"].startswith("https://")


def test_families_have_distinct_dates() -> None:
    oracle.current_ids(CATALOG)  # raises on a clash


def test_planted_pii_and_injections_point_at_catalogued_documents() -> None:
    for name in ("planted_pii.toml", "planted_injections.toml"):
        with (ROOT / "eval" / name).open("rb") as handle:
            data = tomllib.load(handle)
        for entry in data.get("pii", []) + data.get("injection", []):
            assert entry["doc"] in CATALOG


def test_planted_values_really_appear_in_their_documents() -> None:
    with (ROOT / "eval" / "planted_pii.toml").open("rb") as handle:
        pii = tomllib.load(handle)["pii"]
    for entry in pii:
        text = (ROOT / "data" / CATALOG[entry["doc"]]["path"]).read_text(encoding="utf-8")
        for value in entry["values"]:
            assert value["value"] in text, value["value"]


def test_dev_queries_name_known_documents_only() -> None:
    lines = (ROOT / "eval" / "queries_dev.jsonl").read_text(encoding="utf-8").splitlines()
    queries = [json.loads(line) for line in lines if line.strip()]
    assert len(queries) == 62
    for query in queries:
        for gold in query["gold"]:
            assert gold["doc"] in CATALOG
