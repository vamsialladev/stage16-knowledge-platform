"""The O1 measurement (amendment A53) with stand-ins for the database and the models."""

from __future__ import annotations

import copy
from typing import Any

import pytest

from scripts import o1_job

JOB = {"run_id": "1", "attempt": "1", "job": "o1-latency", "runner": "r1"}
SWEEP = {5: (0.865, 0.81, 345.0), 10: (0.904, 0.83, 587.0), 20: (0.923, 0.85, 1176.0), 30: (0.923, 0.85, 2247.0)}


class Fakes:
    def __init__(self, benches: list[float], verdict_p95: list[float]) -> None:
        self.benches = list(benches)
        self.verdict_p95 = list(verdict_p95)
        self.events: list[str] = []

    def settle(self) -> dict[str, Any]:
        self.events.append("settle")
        bench = self.benches.pop(0) if len(self.benches) > 1 else self.benches[0]
        return {
            "vacuumed": True,
            "bench_p50_ms": bench,
            "cpu_model": "Test CPU",
            "cpus": 4,
            "valid": o1_job.runner_valid(bench),
        }

    def sweep_depth(self, depth: int) -> dict[str, Any]:
        self.events.append(f"sweep {depth}")
        recall, mrr, p95 = SWEEP[depth]
        return {"depth": depth, "recall_at_5": recall, "mrr_at_10": mrr, "worst_p50_ms": p95 / 2, "worst_p95_ms": p95}

    def verdict_run(self, depth: int) -> dict[str, Any]:
        self.events.append(f"verdict {depth}")
        p95 = self.verdict_p95.pop(0)
        return {"p50_ms": p95 / 2, "p95_ms": p95}

    def measure(self) -> dict[str, Any]:
        return o1_job.measure(
            depths=sorted(SWEEP),
            sweep_depth=self.sweep_depth,
            verdict_run=self.verdict_run,
            settle=self.settle,
            job=JOB,
            budget_ms=800.0,
        )


def test_every_timing_follows_a_settle_and_the_rule_picks_the_depth() -> None:
    fakes = Fakes([108.0], [560.0, 590.0, 575.0])
    report = fakes.measure()
    assert report["choice"]["depth"] == 10  # best recall within 800 ms
    timings = [i for i, e in enumerate(fakes.events) if e.startswith(("sweep", "verdict"))]
    assert all(fakes.events[i - 1] == "settle" for i in timings)
    verdict = o1_job.judge(report)
    assert verdict == {
        "result": "PASS",
        "problems": [],
        "worst_valid_p95_ms": 590.0,
        "worst_valid_run": 2,
        "cpu_model": "Test CPU",
        "depth": 10,
    }
    assert o1_job.exit_code(verdict) == 0


def test_an_honest_fail_is_reported_not_a_ci_failure() -> None:
    fakes = Fakes([108.0], [700.0, 820.0, 760.0])
    verdict = o1_job.judge(fakes.measure())
    assert verdict["result"] == "FAIL" and verdict["worst_valid_p95_ms"] == 820.0
    assert o1_job.exit_code(verdict) == 0


def test_a_slow_runner_at_the_start_invalidates_the_job() -> None:
    fakes = Fakes([169.0], [])
    report = fakes.measure()
    assert report["status"] == "INVALID-RUNNER" and "sweep 5" not in fakes.events
    verdict = o1_job.judge(report)
    assert verdict["result"] == "INVALID-RUNNER" and o1_job.exit_code(verdict) == o1_job.EXIT_INVALID_RUNNER


def test_an_invalid_verdict_run_is_kept_and_run_again_once() -> None:
    # start + 4 sweep depths valid; verdict run 1 slow then fine; runs 2 and 3 fine
    fakes = Fakes([108.0] * 5 + [150.0, 110.0, 110.0, 110.0], [900.0, 600.0, 610.0, 620.0])
    report = fakes.measure()
    statuses = [(r["run"], r["attempt"], r["status"]) for r in report["verdict_runs"]]
    assert statuses == [(1, 1, "INVALID-RUNNER"), (1, 2, "VALID"), (2, 1, "VALID"), (3, 1, "VALID")]
    verdict = o1_job.judge(report)
    assert verdict["result"] == "PASS" and verdict["worst_valid_p95_ms"] == 620.0  # the invalid 900 ms run is kept


def test_no_valid_run_is_reported_as_such() -> None:
    fakes = Fakes([108.0] * 5 + [150.0] * 6, [600.0] * 6)
    verdict = o1_job.judge(fakes.measure())
    assert verdict["result"] == "NO-VALID-RUN"


def test_the_runner_threshold_is_25_percent_over_the_reference() -> None:
    assert o1_job.runner_valid(135.7) and not o1_job.runner_valid(135.8)


def measured() -> dict[str, Any]:
    return Fakes([108.0], [560.0, 590.0, 575.0]).measure()


@pytest.mark.parametrize("where", ["sweep", "verdict_runs"])
def test_the_gate_fails_when_a_timing_skipped_vacuum(where: str) -> None:
    report = copy.deepcopy(measured())
    report[where][0]["settle"]["vacuumed"] = False
    verdict = o1_job.judge(report)
    assert verdict["result"] == "MEASUREMENT-INVALID" and "VACUUM ANALYZE" in verdict["problems"][0]
    assert o1_job.exit_code(verdict) == o1_job.EXIT_MEASUREMENT_INVALID


@pytest.mark.parametrize("where", ["sweep", "verdict_runs"])
def test_the_gate_fails_when_a_timing_skipped_the_benchmark(where: str) -> None:
    report = copy.deepcopy(measured())
    del report[where][-1]["settle"]["bench_p50_ms"]
    verdict = o1_job.judge(report)
    assert verdict["result"] == "MEASUREMENT-INVALID" and "benchmark" in verdict["problems"][0]


def test_the_gate_fails_when_sweep_and_verdict_ran_in_different_jobs() -> None:
    report = copy.deepcopy(measured())
    for row in report["sweep"]:
        row["job"] = {**JOB, "run_id": "2", "runner": "r2"}  # a sweep taken from another job
    verdict = o1_job.judge(report)
    assert verdict["result"] == "MEASUREMENT-INVALID"
    assert any("different job" in p for p in verdict["problems"])


def test_the_gate_fails_when_the_verdict_timed_another_depth() -> None:
    report = copy.deepcopy(measured())
    report["verdict_runs"][1]["depth"] = 20
    assert o1_job.judge(report)["result"] == "MEASUREMENT-INVALID"


def test_settle_vacuums_then_benchmarks_then_checks_the_runner() -> None:
    calls: list[str] = []

    def vacuum() -> None:
        calls.append("vacuum")

    def score(query: str, texts: Any) -> list[float]:
        calls.append("score")
        return [0.0] * len(texts)

    settle = o1_job.make_settle(vacuum, score, cpu=lambda: {"cpu_model": "Test CPU", "cpus": 4})
    check = settle()
    assert calls[0] == "vacuum" and calls[1:] == ["score"] * 21  # warm-up + 20 timed calls
    assert check["vacuumed"] and check["valid"] and check["cpu_model"] == "Test CPU" and check["cpus"] == 4
    assert set(check) == {"vacuumed", "bench_p50_ms", "bench_max_ms", "cpu_model", "cpus", "valid"}


def test_the_report_renders() -> None:
    report = measured()
    text = o1_job.markdown(report, o1_job.judge(report))
    assert "**O1: PASS**, worst valid run p95 590.0 ms at depth 10 on Test CPU." in text
    assert "| 10 | 0.904 | 0.830 |" in text and "| 2 | 1 | 10 | 295.0 / 590.0 |" in text
