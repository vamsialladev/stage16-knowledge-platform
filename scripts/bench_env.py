"""Where a latency number was measured: the runner's CPU and a fixed reranker micro-benchmark (handoff A51).

The dev evaluation, the tuning sweep and the Search job each record this before and after their timed work, so a
latency difference between jobs can be split into "the machine was slower" and "the job made it slower" instead of
guessed. The benchmark text is fixed and synthetic; nothing from the corpus or the queries is used.
"""

from __future__ import annotations

import os
import platform
import statistics
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

QUERY = "late checkout fee for guests on the club floor"
PASSAGES = [
    f"Section {i}. Guests may ask the front desk about late checkout, room service hours, the pool towel policy, "
    f"parking for oversized vehicles and the club floor breakfast; staff should answer from the current policy "
    f"and escalate anything about refunds to the duty manager. Note {i} of the fixed benchmark text."
    for i in range(20)
]


def cpu_info(cpuinfo: Path = Path("/proc/cpuinfo")) -> dict[str, Any]:
    """CPU model and count. Linux reads ``/proc/cpuinfo``; elsewhere the model comes from ``platform``."""
    model = ""
    if cpuinfo.exists():
        for line in cpuinfo.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.lower().startswith("model name"):
                model = line.split(":", 1)[1].strip()
                break
    return {
        "cpu_model": model or platform.processor() or "unknown",
        "cpus": os.cpu_count(),
        "python": platform.python_version(),
        "system": platform.system(),
    }


def rerank_benchmark(
    score: Callable[[str, Sequence[str]], Sequence[float]],
    repeats: int = 20,
    clock: Callable[[], float] = time.perf_counter,
) -> dict[str, float]:
    """Time ``score(QUERY, PASSAGES)`` (20 passages, the shape of one rerank call), after one warm-up call."""
    score(QUERY, PASSAGES)
    times = []
    for _ in range(repeats):
        started = clock()
        score(QUERY, PASSAGES)
        times.append((clock() - started) * 1000)
    times.sort()
    return {
        "calls": repeats,
        "passages": len(PASSAGES),
        "p50_ms": round(statistics.median(times), 1),
        "max_ms": round(times[-1], 1),
    }


def snapshot(score: Callable[[str, Sequence[str]], Sequence[float]]) -> dict[str, Any]:
    return {**cpu_info(), "rerank_20_passages": rerank_benchmark(score)}
