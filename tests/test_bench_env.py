from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from scripts import bench_env


def test_cpu_info_reads_the_model_name(tmp_path: Path) -> None:
    fake = tmp_path / "cpuinfo"
    fake.write_text("processor\t: 0\nmodel name\t: AMD EPYC 7763 64-Core Processor\n", encoding="utf-8")
    info = bench_env.cpu_info(fake)
    assert info["cpu_model"] == "AMD EPYC 7763 64-Core Processor" and info["cpus"] >= 1


def test_cpu_info_without_proc_still_reports_something(tmp_path: Path) -> None:
    assert bench_env.cpu_info(tmp_path / "missing")["cpu_model"]


def test_the_benchmark_times_each_call_after_a_warm_up() -> None:
    calls: list[int] = []
    ticks = iter(float(t) / 1000 for t in range(0, 1000))

    def score(query: str, texts: Sequence[str]) -> list[float]:
        calls.append(len(texts))
        return [0.0] * len(texts)

    result = bench_env.rerank_benchmark(score, repeats=5, clock=lambda: next(ticks))
    assert calls == [20] * 6  # one warm-up, then five timed calls
    assert result == {"calls": 5, "passages": 20, "p50_ms": 1.0, "max_ms": 1.0}


def test_the_benchmark_text_is_fixed_and_synthetic() -> None:
    assert len(bench_env.PASSAGES) == 20 and all("benchmark" in p for p in bench_env.PASSAGES)
