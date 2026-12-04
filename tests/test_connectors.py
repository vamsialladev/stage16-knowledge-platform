from __future__ import annotations

import shutil
from datetime import date
from pathlib import Path

from kplatform import connectors
from kplatform.registry import Registry

ROOT = Path(__file__).resolve().parent.parent

CATALOG = """
[[doc]]
id = "t-policy"
path = "synthetic/policy.md"
tenant = "tenant-a"
properties = ["beach-resort"]
roles = ["guest", "staff"]
classification = "public"
family = "t-policy"
effective = "2026-01-01"
source = "stage16"
trust = "owned"

[[doc]]
id = "t-missing"
path = "synthetic/not-there.md"
tenant = "tenant-a"
properties = ["beach-resort"]
roles = ["staff"]
classification = "internal"
family = "t-missing"
effective = "2026-01-01"
source = "stage16"
trust = "owned"

[[doc]]
id = "t-no-roles"
path = "synthetic/no-roles.md"
tenant = "tenant-a"
properties = ["beach-resort"]
classification = "internal"
family = "t-no-roles"
effective = "2026-01-01"
source = "stage16"
trust = "owned"
"""


def folder(tmp_path: Path) -> connectors.FolderConnector:
    (tmp_path / "synthetic").mkdir()
    (tmp_path / "synthetic" / "policy.md").write_text("# Pets\nDogs are welcome up to 40 lbs.", encoding="utf-8")
    (tmp_path / "synthetic" / "no-roles.md").write_text("# Notes\nSome internal notes here.", encoding="utf-8")
    (tmp_path / "catalog.toml").write_text(CATALOG, encoding="utf-8")
    return connectors.FolderConnector(tmp_path / "catalog.toml", tmp_path)


def test_scan_hashes_present_files_and_marks_missing_ones(tmp_path: Path) -> None:
    found = {item.entry["id"]: item for item in folder(tmp_path).scan()}
    assert len(found["t-policy"].digest) == 64
    assert found["t-missing"].digest == ""
    assert len(found["t-no-roles"].digest) == 64  # invalid entry: still handed to the gate, which quarantines it


def test_a_poll_ingests_new_files_and_only_changed_ones_afterwards(tmp_path: Path) -> None:
    connector = folder(tmp_path)
    registry, known = Registry(), {}
    first = connectors.poll_once(connector, registry, known, date(2026, 12, 4))
    assert {r.doc_id: r.status for r in first} == {"t-policy": "indexed", "t-no-roles": "quarantined"}
    assert connectors.poll_once(connector, registry, known, date(2026, 12, 4)) == []
    (tmp_path / "synthetic" / "policy.md").write_text("# Pets\nDogs up to 50 lbs are welcome.", encoding="utf-8")
    again = connectors.poll_once(connector, registry, known, date(2026, 12, 4))
    assert [r.doc_id for r in again] == ["t-policy"]


def test_watch_polls_the_given_number_of_times(tmp_path: Path) -> None:
    connector = folder(tmp_path)
    sleeps: list[float] = []
    known = connectors.watch(connector, Registry(), interval=60, polls=3, sleep=sleeps.append)
    assert sleeps == [60, 60]
    assert set(known) == {"t-policy", "t-no-roles"}


def test_the_real_catalogue_scans_every_document() -> None:
    items = connectors.FolderConnector().scan()
    assert len(items) == 29 and all(item.digest for item in items)


def test_scan_uses_the_data_root_for_public_documents(tmp_path: Path) -> None:
    raw = tmp_path / "public" / "raw"
    raw.mkdir(parents=True)
    shutil.copy(ROOT / "data" / "public" / "raw" / "ftc-fees-rule-faq.txt", raw)
    catalog_text = (ROOT / "data" / "catalog.toml").read_text(encoding="utf-8")
    start = catalog_text.index('id = "ftc-fees-rule-faq"')
    block = "[[doc]]\n" + catalog_text[start : catalog_text.index("[[doc]]", start)]
    (tmp_path / "catalog.toml").write_text(block, encoding="utf-8")
    items = connectors.FolderConnector(tmp_path / "catalog.toml", tmp_path).scan()
    assert [item.path.name for item in items] == ["ftc-fees-rule-faq.txt"]
