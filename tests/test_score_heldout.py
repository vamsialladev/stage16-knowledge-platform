"""The held-out scorer's refusals and its public summary (the sealed file itself never enters this repository)."""

from __future__ import annotations

import json
import re
from pathlib import Path

from kplatform import config
from scripts import score_heldout

DEV_REPORT = Path(__file__).resolve().parent.parent / "results" / "dev" / "dev-47436415264" / "report.json"


def frozen(tmp_path: Path, digest: str | None = None) -> Path:
    path = tmp_path / "frozen_config.sha256"
    path.write_text(f"{digest or config.digest()}  config/platform.toml\n", encoding="utf-8")
    return path


def test_a_file_that_is_not_the_sealed_set_is_refused(tmp_path: Path) -> None:
    fake = tmp_path / "heldout_queries.jsonl"
    fake.write_text('{"id": "x"}\n', encoding="utf-8")
    problems = score_heldout.refusals(fake, [], frozen(tmp_path))
    assert problems == ["held-out file does not match eval/sealed.sha256"]


def test_a_missing_file_is_refused(tmp_path: Path) -> None:
    problems = score_heldout.refusals(tmp_path / "nope.jsonl", [], frozen(tmp_path))
    assert problems[0].startswith("held-out file not found")


def test_an_unfrozen_or_changed_configuration_is_refused(tmp_path: Path) -> None:
    missing = score_heldout.refusals(tmp_path / "nope.jsonl", [], tmp_path / "absent.sha256")
    assert "the configuration is not frozen" in missing[1]
    changed = score_heldout.refusals(tmp_path / "nope.jsonl", [], frozen(tmp_path, "0" * 64))
    assert changed[1] == "config/platform.toml differs from the frozen configuration"


def test_a_second_scoring_is_refused(tmp_path: Path) -> None:
    published = tmp_path / "results-heldout"
    (published / "heldout-123").mkdir(parents=True)
    (published / "heldout-123" / "summary.json").write_text("{}", encoding="utf-8")
    problems = score_heldout.refusals(tmp_path / "nope.jsonl", [published], frozen(tmp_path))
    assert problems[-1].startswith("a held-out summary already exists")


def test_the_summary_holds_aggregates_only() -> None:
    report = json.loads(DEV_REPORT.read_text(encoding="utf-8"))
    report["sealed_sha256"] = "f" * 64
    report["sealed_store_commit"], report["commit"] = report["commit"], "a" * 40
    summary = score_heldout.aggregate(report)
    assert summary["commit"] == "a" * 40 and summary["sealed_store_commit"]
    text = json.dumps(summary)
    assert not re.search(r'"[dh]\d\d"', text)  # no query id anywhere
    assert "missed" not in text and "recall_by_category" not in text and "results_changed" not in text
    assert set(summary["systems"]["P"]) == set(score_heldout.AGGREGATE_FIELDS)
    assert summary["sealed_sha256"] == "f" * 64
    assert any(m["mark"] == "Q1 recall@5 (held-out)" for m in summary["marks"])
