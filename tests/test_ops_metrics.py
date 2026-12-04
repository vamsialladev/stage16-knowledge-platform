from __future__ import annotations

import random
import tomllib
from datetime import date
from pathlib import Path

from kplatform import catalog
from scripts import ops_metrics as ops


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


def test_every_generated_version_is_a_valid_catalogue_entry(tmp_path: Path) -> None:
    for n in range(3):
        ops.write_version(tmp_path, n, f"LX00000{n}", date(2025, 1, 1))
    entries = tomllib.loads((tmp_path / "catalog.toml").read_text("utf-8"))["doc"]
    tenants = catalog.load_tenants()
    for entry in entries:
        meta, issues = catalog.validate(entry, tenants)
        assert meta is not None and not issues, issues
        assert (tmp_path / entry["path"]).is_file()
    assert [e["effective"] for e in entries] == ["2025-01-01", "2025-01-02", "2025-01-03"]
    assert "LX000001" in (tmp_path / entries[1]["path"]).read_text("utf-8")


def test_served_needs_the_new_version_and_no_older_one() -> None:
    v1, v2 = ops.version_doc_id(1), ops.version_doc_id(2)
    assert ops.served([v2, "other-doc"], 2)
    assert not ops.served([v2, v1], 2)  # the old version still returned
    assert not ops.served([v1], 2)
    assert not ops.served([], 2)


def simulate(changes: int, ingest_s: float = 1.5) -> list[ops.Change]:
    """A store that picks up whatever was written at each poll, taking ``ingest_s`` to do it."""
    clock = FakeClock()
    state = {"written": -1, "served": -1}

    def sync() -> None:
        clock.now += ingest_s
        state["served"] = state["written"]

    def write(n: int) -> None:
        state["written"] = n

    return ops.run_freshness(
        sync,
        lambda: [ops.version_doc_id(state["served"])],
        write,
        changes,
        random.Random(16),  # noqa: S311 - a test schedule
        clock,
        clock.sleep,
    )


def test_the_lag_is_the_wait_for_the_next_poll_plus_ingest() -> None:
    changes = simulate(20)
    assert [c.version for c in changes] == list(range(1, 21))
    for c in changes:
        assert c.lag_s is not None
        # written some time after the last poll; served at the next poll plus ingest, within one probe step
        expected = ops.POLL_SECONDS - c.seconds_since_last_poll + 1.5
        assert abs(c.lag_s - expected) <= 0.5, (c, expected)
    summary = ops.summarise_freshness(changes, 300)
    assert summary["result"] == "PASS" and summary["never_served"] == []
    assert summary["p95_s"] <= ops.POLL_SECONDS + 2


def test_a_version_that_never_appears_is_reported_and_fails() -> None:
    clock = FakeClock()
    rng = random.Random(1)  # noqa: S311 - a test schedule
    changes = ops.run_freshness(lambda: None, lambda: [], lambda n: None, 2, rng, clock, clock.sleep, give_up_s=120)
    assert [c.lag_s for c in changes] == [None, None]
    summary = ops.summarise_freshness(changes, 300)
    assert summary["result"] == "FAIL" and summary["never_served"] == [1, 2]


def test_ingest_summary_uses_the_worst_run() -> None:
    runs = [{"a": 1.0, "b": 2.0}, {"a": 1.0, "b": 40.0}]
    summary = ops.summarise_ingest(runs, 30)
    assert summary["worst_run_p95_s"] == 40.0 and summary["result"] == "FAIL"
    assert summary["per_document_s"]["b"] == [2.0, 40.0]
