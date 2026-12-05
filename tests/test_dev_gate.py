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


# ----- the one waiver (owner decision 9) -----


def lose(rows: dict[str, dict], *qids: str) -> dict[str, dict]:
    return {qid: ({**row, "recall": 0.0} if qid in qids else row) for qid, row in rows.items()}


def test_the_committed_waiver_is_d29_only_with_its_decision_evidence_and_cost() -> None:
    assert set(dev_gate.WAIVERS) == {"d29"}
    waiver = dev_gate.WAIVERS["d29"]
    assert "owner decision 9" in waiver["decision"]
    assert "attempt 3" in waiver["evidence"] and "6975P-C" in waiver["evidence"] and "714.5 ms" in waiver["evidence"]
    assert "0.923 -> 0.904" in waiver["cost"]
    assert dev_gate.waiver_problems(dev_gate.WAIVERS) == []


def test_losing_d29_is_reported_as_waived_not_failed() -> None:
    base_report, base_rows = dev_gate.load(dev_gate.BASELINE)
    outcome = dev_gate.check((base_report, base_rows), (base_report, lose(base_rows, "d29")))
    assert outcome["result"] == "PASS" and outcome["lost"] == []
    assert list(outcome["waived"]) == ["d29"]


def test_losing_any_query_other_than_d29_still_fails() -> None:
    base_report, base_rows = dev_gate.load(dev_gate.BASELINE)
    others = sorted(dev_gate.found(base_rows) - {"d29"})
    assert len(others) > 40
    for qid in others:
        outcome = dev_gate.check((base_report, base_rows), (base_report, lose(base_rows, qid, "d29")))
        assert outcome["result"] == "FAIL" and outcome["lost"] == [qid], qid


def test_a_waiver_without_a_decision_reference_fails() -> None:
    base_report, base_rows = dev_gate.load(dev_gate.BASELINE)
    for waiver in ({"cost": "recall@5 0.923 -> 0.904"}, {"decision": "agreed in chat"}, {"decision": ""}):
        outcome = dev_gate.check((base_report, base_rows), (base_report, lose(base_rows, "d29")), {"d29": waiver})
        assert outcome["result"] == "FAIL"
        assert "waiver 'd29': names no owner decision" in outcome["failures"]


def test_a_waiver_matches_only_the_exact_id_never_a_pattern() -> None:
    base_report, base_rows = dev_gate.load(dev_gate.BASELINE)
    decision = {"decision": "owner decision 9"}
    for key in ("d2.", "d2*", "d.*", "d29|d02", "D29", "d029", " d29"):
        outcome = dev_gate.check(
            (base_report, base_rows), (base_report, lose(base_rows, "d29", "d02")), {key: decision}
        )
        assert outcome["result"] == "FAIL", key
        assert outcome["lost"] == ["d02", "d29"], key
        assert f"waiver {key!r}: not one exact dev query id" in outcome["failures"], key
