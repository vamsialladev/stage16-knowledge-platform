"""Score the sealed held-out set ONCE, with the frozen configuration (pre-registration section 6; ADR 0010).

    python scripts/score_heldout.py --queries ../sealed/heldout_queries.jsonl

Runs only in the private store repository's manual workflow, which checks out this repository at the frozen
commit. Refuses to run when:

* the queries file does not match ``eval/sealed.sha256``;
* ``config/platform.toml`` does not match ``eval/frozen_config.sha256`` (written when the configuration was frozen);
* ``results/heldout/`` (here, or in ``--published`` for a checkout of ``main``) already holds a summary.

Scores B0 and the platform (P) with the dev-evaluation code, three runs, then writes two things:

* the full report (with per-query rows) under ``--out``, which stays in the private repository's artefacts;
* ``summary.json`` with aggregate numbers only: no query text, no spans, no query ids (owner decision 1,
  2026-12-04). Only the summary, the set hash and the frozen-config hash come back to this repository.

``--commit`` names the public commit that was checked out: in the private repository's workflow ``GITHUB_SHA`` is
that repository's own commit, and Actions does not let a workflow override it.

Nothing is tuned after the result is seen; anything learned goes to the roadmap.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from scripts import check_sealed, eval_dev  # noqa: E402

SEALED_NAME = "heldout_queries.jsonl"
FROZEN = ROOT / "eval" / "frozen_config.sha256"
PUBLISHED = ROOT / "results" / "heldout"
AGGREGATE_FIELDS = ("recall_at_5", "mrr_at_10", "ndcg_at_10", "safety", "latency_ms_per_run")


def refusals(queries: Path, published: list[Path], frozen: Path = FROZEN) -> list[str]:
    from kplatform import config

    problems = []
    expected = check_sealed.parse_hash_file((ROOT / "eval" / "sealed.sha256").read_text(encoding="utf-8"))
    if not queries.is_file():
        problems.append(f"held-out file not found: {queries}")
    elif check_sealed.sha256_of(queries) != expected.get(SEALED_NAME):
        problems.append("held-out file does not match eval/sealed.sha256")
    if not frozen.is_file():
        problems.append("eval/frozen_config.sha256 is missing: the configuration is not frozen")
    elif frozen.read_text(encoding="utf-8").split()[0] != config.digest():
        problems.append("config/platform.toml differs from the frozen configuration")
    for folder in published:
        if any(folder.glob("*/summary.json")) or (folder / "summary.json").is_file():
            problems.append(f"a held-out summary already exists in {folder}: the set is scored once")
    return problems


def aggregate(report: dict[str, Any]) -> dict[str, Any]:
    """The public part of a held-out report: aggregates and marks, nothing that names or quotes a query."""
    systems = {name: {k: s[k] for k in AGGREGATE_FIELDS} for name, s in report["systems"].items()}
    return {
        "registration": report["registration"],
        "commit": report["commit"],
        "sealed_store_commit": report.get("sealed_store_commit"),
        "actions_run": report["actions_run"],
        "config_sha256": report["config_sha256"],
        "sealed_sha256": report["sealed_sha256"],
        "runs": report["runs"],
        "queries": report["queries"],
        "answerable": report["answerable"],
        "systems": systems,
        "comparisons": report["comparisons"],
        "marks": [{**m, "mark": m["mark"].replace("(dev)", "(held-out)")} for m in report["marks"]],
    }


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - runs once, in the private repository's CI
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--queries", type=Path, required=True)
    parser.add_argument("--commit", required=True, help="the public commit checked out (the frozen commit)")
    parser.add_argument("--published", type=Path, action="append", default=[])
    parser.add_argument("--label", default="heldout")
    parser.add_argument("--out", type=Path, default=ROOT / "heldout-private")
    parser.add_argument("--vector-cache", type=Path, default=ROOT / "vector-cache" / "vectors.sqlite")
    args = parser.parse_args(argv)
    problems = refusals(args.queries, [PUBLISHED, *args.published])
    for problem in problems:
        print(f"REFUSED  {problem}", file=sys.stderr)
    if problems:
        return 2
    code = eval_dev.main(
        [
            "--queries",
            str(args.queries),
            "--systems",
            "B0,P",
            "--runs",
            "3",
            "--label",
            args.label,
            "--out",
            str(args.out),
            "--vector-cache",
            str(args.vector_cache),
        ]
    )
    report = json.loads((args.out / args.label / "report.json").read_text(encoding="utf-8"))
    report["sealed_sha256"] = check_sealed.sha256_of(args.queries)
    report["sealed_store_commit"] = report["commit"]  # GITHUB_SHA in the private repository's workflow
    report["commit"] = args.commit
    summary = aggregate(report)
    target = args.out / args.label / "summary.json"
    target.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8", newline="\n")
    for mark in summary["marks"]:
        print(f"{mark['result']:>5}  {mark['mark']}: {mark['value']} (target {mark['target']})")
    print(f"summary (aggregates only): {target.as_posix()}")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
