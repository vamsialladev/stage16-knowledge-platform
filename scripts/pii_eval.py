"""PII detector recall on generated synthetic records, rules alone and rules plus the NER model (mark G3).

    python scripts/pii_eval.py            # rules only (laptop)
    python scripts/pii_eval.py --ner      # rules + en_core_web_sm (CI)
    python scripts/pii_eval.py --ner --seed 17   # the tuning set (handoff A31)

A value counts as caught when it no longer appears in the redacted text. Reported per type; the mark (recall
>= 0.95 over planted and generated values) is judged at M3. Output: results/pii/pii-eval-<mode>[-seed<N>].json.

Seed 16 is the scored set and is never tuned on (A31): its report lists only the record number and type of each
miss. Any other seed is a tuning set and its report also shows the missed value and the record text (all invented).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from eval.pii_generated import SEED, generate  # noqa: E402
from kplatform import ner, pii  # noqa: E402


def norm(text: str) -> str:
    return " ".join(text.lower().split())


def evaluate(count: int, use_ner: bool, seed: int = SEED) -> dict:
    finder = ner.find_names if use_ner else None
    per_type: dict[str, list[int]] = {}
    missed: list[dict] = []
    for index, record in enumerate(generate(count, seed)):
        redacted = norm(pii.redact(record.text, finder).text)
        for value in record.values:
            caught = norm(value.value) not in redacted
            stats = per_type.setdefault(value.kind, [0, 0])
            stats[0] += int(caught)
            stats[1] += 1
            if not caught:
                miss = {"record": index, "type": value.kind}
                if seed != SEED:  # the scored set's misses stay unread (A31)
                    miss |= {"value": value.value, "text": record.text}
                missed.append(miss)
    caught = sum(found for found, _ in per_type.values())
    total = sum(count_ for _, count_ in per_type.values())
    return {
        "mode": "rules+ner" if use_ner else "rules",
        "seed": seed,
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
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--out", type=Path, default=ROOT / "results" / "pii")
    args = parser.parse_args(argv)
    if args.ner and not ner.available():
        print("FAIL  --ner needs spaCy and en_core_web_sm (requirements-platform.txt)", file=sys.stderr)
        return 2
    report = evaluate(args.count, args.ner, args.seed)
    args.out.mkdir(parents=True, exist_ok=True)
    suffix = "" if args.seed == SEED else f"-seed{args.seed}"
    target = args.out / f"pii-eval-{report['mode']}{suffix}.json"
    target.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    per = ", ".join(f"{k} {v['caught']}/{v['total']}" for k, v in report["per_type"].items())
    head = f"{report['mode']}, seed {args.seed}: {report['caught']}/{report['total']} values caught"
    print(f"{head} ({report['recall']}); {per}")
    for miss in report["missed"]:
        if "text" in miss:
            print(f"  missed {miss['type']} {miss['value']!r} in: {miss['text']}")
    print(f"report: {target.as_posix()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
