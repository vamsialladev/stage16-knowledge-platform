"""The dev regression gate, on copies of the committed baseline report (no models, no database)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from scripts import dev_gate


def copy_baseline(tmp_path: Path) -> Path:
    target = tmp_path / "new"
    shutil.copytree(dev_gate.BASELINE, target)
    return target


def edit_rows(folder: Path, change) -> None:
    path = folder / "per_query.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    rows = [r for r in (change(r) for r in rows) if r is not None]
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


def edit_report(folder: Path, change) -> None:
    path = folder / "report.json"
    report = json.loads(path.read_text(encoding="utf-8"))
    change(report)
    path.write_text(json.dumps(report), encoding="utf-8")


def test_the_baseline_passes_against_itself(tmp_path: Path) -> None:
    new = copy_baseline(tmp_path)
    assert dev_gate.main(["--report", str(new)]) == 0
    outcome = json.loads((new / "gate.json").read_text(encoding="utf-8"))
    assert outcome["result"] == "PASS" and outcome["lost"] == [] and outcome["gained"] == []


def test_one_lost_query_fails(tmp_path: Path) -> None:
    new = copy_baseline(tmp_path)
    edit_rows(new, lambda r: {**r, "recall": 0.0} if r["system"] == "P" and r["id"] == "d02" else r)
    outcome = dev_gate.check(dev_gate.load(dev_gate.BASELINE), dev_gate.load(new))
    assert outcome["result"] == "FAIL" and outcome["lost"] == ["d02"]
    assert dev_gate.main(["--report", str(new)]) == 1


def test_a_lost_query_in_another_system_is_not_the_gate(tmp_path: Path) -> None:
    new = copy_baseline(tmp_path)
    edit_rows(new, lambda r: {**r, "recall": 0.0} if r["system"] == "B0" and r["id"] == "d02" else r)
    assert dev_gate.check(dev_gate.load(dev_gate.BASELINE), dev_gate.load(new))["result"] == "PASS"


def test_a_newly_found_query_is_reported_not_failed(tmp_path: Path) -> None:
    new = copy_baseline(tmp_path)
    edit_rows(new, lambda r: {**r, "recall": 1.0} if r["system"] == "P" and r["id"] == "d04" else r)
    outcome = dev_gate.check(dev_gate.load(dev_gate.BASELINE), dev_gate.load(new))
    assert outcome["result"] == "PASS" and outcome["gained"] == ["d04"]


def test_any_safety_event_fails(tmp_path: Path) -> None:
    new = copy_baseline(tmp_path)

    def leak(report: dict) -> None:
        report["systems"]["P"]["safety"]["cross_tenant_chunks"]["count"] = 1

    edit_report(new, leak)
    outcome = dev_gate.check(dev_gate.load(dev_gate.BASELINE), dev_gate.load(new))
    assert outcome["failures"] == ["safety: cross_tenant_chunks = 1"]


def test_a_query_missing_from_the_new_report_fails(tmp_path: Path) -> None:
    new = copy_baseline(tmp_path)
    edit_rows(new, lambda r: None if r["system"] == "P" and r["id"] == "d10" else r)
    assert (
        "query missing from the new report: d10"
        in dev_gate.check(dev_gate.load(dev_gate.BASELINE), dev_gate.load(new))["failures"]
    )


def test_recall_below_the_baseline_floor_fails(tmp_path: Path) -> None:
    new = copy_baseline(tmp_path)

    def drop(report: dict) -> None:
        report["systems"]["P"]["recall_at_5"]["estimate"] = 0.5

    edit_report(new, drop)
    failures = dev_gate.check(dev_gate.load(dev_gate.BASELINE), dev_gate.load(new))["failures"]
    assert any("below the baseline's CI lower bound" in f for f in failures)
