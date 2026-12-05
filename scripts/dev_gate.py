"""Regression gate: a new dev report against the committed baseline report (handoff A41, A52).

    python scripts/dev_gate.py --report results/dev/dev-<run> [--baseline results/dev/dev-47436415264]

**Rule, written before the gate was run on any new report (A52).** For the platform (system ``P``):

1. Every safety count is 0: leak queries, stale queries, cross-tenant chunks, planted PII values, unflagged
   injections, post-check removals.
2. No lost query: every answerable dev query whose top 5 held a relevant chunk in the baseline still does. One
   lost query fails the gate, because P's per-query results have been identical in every run and every database
   build so far (logs 25 to 28). A query newly found is reported, never a failure.
3. Recall@5 is not below the baseline's 95% CI lower bound (a backstop for a change in the query set itself).

Latency is not gated here: O1 is judged by its own mark, and runner speed differs between jobs (A51). Ablations
are reported by the dev report, not gated. Exit 1 on any failure.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
BASELINE = ROOT / "results" / "dev" / "dev-47436415264"
SYSTEM = "P"


def load(folder: Path) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    report = json.loads((folder / "report.json").read_text(encoding="utf-8"))
    rows: dict[str, dict[str, Any]] = {}
    for line in (folder / "per_query.jsonl").read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if row["system"] == SYSTEM:
            rows[row["id"]] = row
    return report, rows


def found(rows: dict[str, dict[str, Any]]) -> set[str]:
    return {qid for qid, row in rows.items() if row["answerable"] and row["recall"]}


def check(
    baseline: tuple[dict[str, Any], dict[str, dict[str, Any]]], new: tuple[dict[str, Any], dict[str, dict[str, Any]]]
) -> dict[str, Any]:
    base_report, base_rows = baseline
    new_report, new_rows = new
    p = new_report["systems"][SYSTEM]
    safety = {name: value["count"] for name, value in p["safety"].items()}
    missing = sorted(set(base_rows) - set(new_rows))
    lost = sorted(found(base_rows) - found(new_rows))
    gained = sorted(found(new_rows) - found(base_rows))
    recall = p["recall_at_5"]["estimate"]
    floor = base_report["systems"][SYSTEM]["recall_at_5"]["low"]
    failures = [f"safety: {name} = {count}" for name, count in safety.items() if count]
    failures += [f"query missing from the new report: {qid}" for qid in missing]
    failures += [f"lost query: {qid} (found in the baseline, not now)" for qid in lost]
    if recall < floor:
        failures.append(f"recall@5 {recall:.3f} below the baseline's CI lower bound {floor:.3f}")
    return {
        "baseline": base_report.get("actions_run"),
        "report": new_report.get("actions_run"),
        "recall_at_5": recall,
        "baseline_recall_at_5": base_report["systems"][SYSTEM]["recall_at_5"]["estimate"],
        "floor": floor,
        "lost": lost,
        "gained": gained,
        "safety": safety,
        "failures": failures,
        "result": "FAIL" if failures else "PASS",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--baseline", type=Path, default=BASELINE)
    args = parser.parse_args(argv)
    outcome = check(load(args.baseline), load(args.report))
    print(
        f"dev gate {outcome['result']}: run {outcome['report']} against baseline run {outcome['baseline']}; "
        f"recall@5 {outcome['recall_at_5']:.3f} (baseline {outcome['baseline_recall_at_5']:.3f}, "
        f"floor {outcome['floor']:.3f}); lost {outcome['lost'] or 'none'}; gained {outcome['gained'] or 'none'}"
    )
    for failure in outcome["failures"]:
        print(f"FAIL  {failure}", file=sys.stderr)
    (args.report / "gate.json").write_text(json.dumps(outcome, indent=2) + "\n", encoding="utf-8", newline="\n")
    return 1 if outcome["failures"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
