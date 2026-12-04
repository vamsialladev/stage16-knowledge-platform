"""PII detector recall on generated synthetic records, rules alone and rules plus the NER model (mark G3).

    python scripts/pii_eval.py            # rules only (laptop)
    python scripts/pii_eval.py --ner      # rules + en_core_web_sm (CI)

A value counts as caught when it no longer appears in the redacted text. Reported per type; the mark (recall
>= 0.95 over planted and generated values) is judged at M3. Output: results/pii/pii-eval-<mode>.json.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from eval.pii_generated import generate  # noqa: E402
from kplatform import ner, pii  # noqa: E402


def norm(text: str) -> str:
    return " ".join(text.lower().split())


def evaluate(count: int, use_ner: bool) -> dict:
    finder = ner.find_names if use_ner else None
    per_type: dict[str, list[int]] = {}
    missed: list[dict] = []
    for index, record in enumerate(generate(count)):
        redacted = norm(pii.redact(record.text, finder).text)
        for value in record.values:
            caught = norm(value.value) not in redacted
            stats = per_type.setdefault(value.kind, [0, 0])
            stats[0] += int(caught)
            stats[1] += 1
            if not caught:
                missed.append({"record": index, "type": value.kind})
    caught = sum(found for found, _ in per_type.values())
    total = sum(count_ for _, count_ in per_type.values())
    return {
        "mode": "rules+ner" if use_ner else "rules",
        "records": count,
        "caught": caught,
        "total": total,
        "recall": round(caught / total, 4) if total else None,
        "per_type": {kind: {"caught": f, "total": t} for kind, (f, t) in sorted(per_type.items())},
        "missed": missed,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--ner", action="store_true")
    parser.add_argument("--count", type=int, default=200)
    parser.add_argument("--out", type=Path, default=ROOT / "results" / "pii")
    args = parser.parse_args(argv)
    if args.ner and not ner.available():
        print("FAIL  --ner needs spaCy and en_core_web_sm (requirements-platform.txt)", file=sys.stderr)
        return 2
    report = evaluate(args.count, args.ner)
    args.out.mkdir(parents=True, exist_ok=True)
    target = args.out / f"pii-eval-{report['mode']}.json"
    target.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    per = ", ".join(f"{k} {v['caught']}/{v['total']}" for k, v in report["per_type"].items())
    print(f"{report['mode']}: {report['caught']}/{report['total']} values caught ({report['recall']}); {per}")
    print(f"report: {target.as_posix()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
