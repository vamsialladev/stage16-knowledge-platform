"""The O1 job runs only when started by hand (amendment A53.1, owner decision 8, 2026-12-05).

Every run of the O1 job is a counted attempt (at most 6), so a push or a pull request must never start one. The
workflow files are read as text: the test needs no YAML library and checks exactly what GitHub reads.
"""

from __future__ import annotations

import re
from pathlib import Path

WORKFLOWS = Path(__file__).resolve().parent.parent / ".github" / "workflows"
O1 = WORKFLOWS / "o1.yml"


def triggers(text: str) -> list[str]:
    """The event names under the top-level ``on:`` key (block form only, as written in this repository)."""
    lines = text.splitlines()
    start = next(i for i, line in enumerate(lines) if re.fullmatch(r"on:\s*", line))
    names = []
    for line in lines[start + 1 :]:
        if line and not line.startswith(" ") and not line.startswith("#"):
            break  # the next top-level key
        match = re.fullmatch(r"  ([a-z_]+):.*", line)
        if match:
            names.append(match.group(1))
    return names


def test_the_o1_workflow_is_started_by_hand_only() -> None:
    text = O1.read_text(encoding="utf-8")
    assert triggers(text) == ["workflow_dispatch"]
    assert not re.search(r"^on:[ \t]*\S", text, re.M), "use the block form so the trigger list is checkable"
    assert "python scripts/o1_job.py" in text


def test_no_other_workflow_runs_the_o1_job() -> None:
    for path in WORKFLOWS.glob("*.y*ml"):
        if path != O1:
            assert "o1_job.py" not in path.read_text(encoding="utf-8"), path.name


def test_the_trigger_reader_sees_every_event() -> None:
    text = "name: x\n\non:\n  pull_request:\n  push:\n    branches: [main]\n  workflow_dispatch:\n\njobs:\n  a:\n"
    assert triggers(text) == ["pull_request", "push", "workflow_dispatch"]
