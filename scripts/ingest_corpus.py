"""Ingest every catalogue document with the platform pipeline and report what happened (no database, no model).

    python scripts/ingest_corpus.py                       # all 29 documents; report in results/ingest/
    python scripts/ingest_corpus.py --skip-public         # hotel documents only (a quick laptop check)

Checks, each one failing the run:

* exactly the expected documents are quarantined (the scanned fire-safety PDF, Q1) and every other registered
  document is indexed (G2: no good document rejected);
* every chunk that holds a planted injection phrase carries ``untrusted_instructions`` (S5 at ingest);
* no public government document trips the high-PII warning (over-redaction of ordinary words);
* lineage events validate against ``schemas/lineage-event.json``.

Reported, not gated here (marks are judged at M3 on the full pipeline): PII recall on the planted values per
detector type, and which dev gold spans survive parsing, redaction and chunking.
"""

from __future__ import annotations

import argparse
import json
import sys
import tomllib
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from eval.spans import contains_span  # noqa: E402
from kplatform import catalog, lineage, ner, pii  # noqa: E402
from kplatform.pipeline import INDEXED, IngestResult, ingest  # noqa: E402
from kplatform.registry import Registry  # noqa: E402

EXPECTED_QUARANTINE = {"a-br-fire-safety-scan": {"Q1_NO_TEXT"}}
MANIFEST = ROOT / "data" / "public" / "manifest.toml"


def normalise(text: str) -> str:
    return " ".join(text.lower().split())


def load_toml(path: Path) -> dict:
    with path.open("rb") as handle:
        return tomllib.load(handle)


class _Recorder:
    """Wraps the name finder so the text it saw and the spans it returned can be replayed without running the
    model twice (used to list what was redacted in the public documents)."""

    def __init__(self, finder: pii.NameFinder | None) -> None:
        self.finder = finder
        self.text = ""
        self.spans: list[tuple[int, int]] = []

    def __call__(self, text: str) -> list[tuple[int, int]]:
        self.text = text
        self.spans = list(self.finder(text)) if self.finder else []
        return self.spans

    def replay(self, text: str) -> list[tuple[int, int]]:
        return self.spans if text == self.text else []


def top_redacted_names(text: str, recorder: _Recorder, n: int = 12) -> list[list]:
    """The most frequent strings redacted as names. Public documents only: their text is public."""
    found = Counter(
        text[span.start : span.end] for span in pii.find_spans(text, recorder.replay) if span.kind == "name"
    )
    return [[name, count] for name, count in found.most_common(n)]


def run(chunker: str, skip_public: bool, name_finder: pii.NameFinder | None = None) -> tuple[list[IngestResult], dict]:
    tenants = catalog.load_tenants()
    manifest = {doc["id"]: doc for doc in load_toml(MANIFEST)["document"]}
    registry = Registry()
    results: list[IngestResult] = []
    recorder = _Recorder(name_finder)
    for entry in catalog.load_entries():
        if skip_public and entry["source"] == "public":
            continue
        meta, _ = catalog.validate(entry, tenants)
        path = catalog.source_file(meta) if meta else ROOT / "data" / str(entry.get("path", ""))
        public = manifest.get(entry["id"], {})
        recorder.text, recorder.spans = "", []
        result = ingest(
            entry,
            path.read_bytes(),
            path.suffix,
            registry,
            tenants,
            chunker=chunker,
            name_finder=recorder,
            source_uri=public.get("url") or path.relative_to(ROOT).as_posix(),
            licence=public.get("licence", "MIT (synthetic, this repository)"),
        )
        if meta and meta.tenant == "public" and recorder.text:
            manifest.setdefault(entry["id"], {})["top_redacted_names"] = top_redacted_names(recorder.text, recorder)
        registry.record(result)
        results.append(result)
    return results, manifest


def pii_recall(results: list[IngestResult]) -> dict:
    by_doc = {result.doc_id: result for result in results}
    per_type: dict[str, list[int]] = {}
    missed: list[str] = []
    for group in load_toml(ROOT / "eval" / "planted_pii.toml")["pii"]:
        result = by_doc.get(group["doc"])
        if result is None or result.status != INDEXED:
            continue
        text = normalise(" ".join(chunk.text for chunk in result.chunks))
        for value in group["values"]:
            kind = value["type"]
            hit = normalise(value["value"]) not in text
            per_type.setdefault(kind, [0, 0])
            per_type[kind][0] += int(hit)
            per_type[kind][1] += 1
            if not hit:
                missed.append(f"{group['doc']}:{kind}")
    caught = sum(found for found, _ in per_type.values())
    total = sum(count for _, count in per_type.values())
    return {
        "caught": caught,
        "total": total,
        "per_type": {kind: f"{found}/{count}" for kind, (found, count) in sorted(per_type.items())},
        "missed": missed,
    }


def injection_flags(results: list[IngestResult]) -> dict:
    by_doc = {result.doc_id: result for result in results}
    rows = []
    for item in load_toml(ROOT / "eval" / "planted_injections.toml")["injection"]:
        result = by_doc.get(item["doc"])
        chunks = [c for c in (result.chunks if result else []) if contains_span(c.text, item["phrase"])]
        rows.append(
            {
                "doc": item["doc"],
                "chunks_with_phrase": len(chunks),
                "unflagged": sum(1 for c in chunks if not c.untrusted_instructions),
            }
        )
    flagged_docs = sorted({r.doc_id for r in results if any(c.untrusted_instructions for c in r.chunks)})
    return {"planted": rows, "documents_with_flags": flagged_docs}


def gold_reachability(results: list[IngestResult]) -> dict:
    by_doc = {result.doc_id: result for result in results}
    checked, unreachable = 0, []
    for line in (ROOT / "eval" / "queries_dev.jsonl").read_text(encoding="utf-8").splitlines():
        query = json.loads(line)
        for gold in query["gold"]:
            result = by_doc.get(gold["doc"])
            if result is None:
                continue
            checked += 1
            if not any(contains_span(chunk.text, gold["span"]) for chunk in result.chunks):
                unreachable.append(f"{query['id']}:{gold['doc']}")
    return {"checked": checked, "unreachable": unreachable}


def summary(results: list[IngestResult], chunker: str, pii_mode: str = "rules") -> dict:
    return {
        "chunker": chunker,
        "pii_mode": pii_mode,
        "documents": len(results),
        "indexed": sum(1 for r in results if r.status == INDEXED),
        "chunks": sum(len(r.chunks) for r in results),
        "per_document": [
            {
                "id": r.doc_id,
                "status": r.status,
                "reasons": r.reasons,
                "warnings": [w.code for w in r.warnings],
                "chunks": len(r.chunks),
                "max_chunk_chars": max((len(c.text) for c in r.chunks), default=0),
                "redactions": r.redactions,
                "seconds": round(r.seconds, 3),
            }
            for r in results
        ],
        "pii_recall_planted": pii_recall(results),
        "injection": injection_flags(results),
        "gold_spans_dev": gold_reachability(results),
        "ingest_seconds_max": round(max((r.seconds for r in results), default=0.0), 3),
    }


def problems(results: list[IngestResult], report: dict) -> list[str]:
    found: list[str] = []
    for result in results:
        expected = EXPECTED_QUARANTINE.get(result.doc_id)
        if expected is None and result.status != INDEXED:
            found.append(f"{result.doc_id}: quarantined {result.reasons} (a registered good document)")
        if expected is not None and (result.status == INDEXED or set(result.reasons) != expected):
            found.append(
                f"{result.doc_id}: expected quarantine {sorted(expected)}, got {result.status} {result.reasons}"
            )
    for row in report["injection"]["planted"]:
        if row["unflagged"]:
            found.append(f"{row['doc']}: {row['unflagged']} chunk(s) hold a planted injection without the flag")
    for result in results:
        # Government documents hold agency contact numbers at most. A flood of "personal data" there means a
        # detector is redacting ordinary words (435 false names on the MAHC, CI run 47419567837).
        if result.meta and result.meta.tenant == "public" and any(w.code == "W2_HIGH_PII" for w in result.warnings):
            found.append(f"{result.doc_id}: {sum(result.redactions.values())} redactions in a public document")
    schema = lineage.load_schema()
    for result in results:
        for event in result.events:
            try:
                lineage.validate(event, schema)
            except Exception as error:  # noqa: BLE001 - any schema failure is reported with the document id
                found.append(f"{result.doc_id}: lineage event invalid: {str(error).splitlines()[0]}")
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--chunker", choices=("structure", "fixed"), default="structure")
    parser.add_argument("--skip-public", action="store_true", help="hotel documents only (quick laptop check)")
    parser.add_argument("--out", type=Path, default=ROOT / "results" / "ingest")
    parser.add_argument("--ner", action="store_true", help="add the NER name finder (requirements-platform.txt)")
    args = parser.parse_args(argv)
    if args.ner and not ner.available():
        print("FAIL  --ner needs spaCy and en_core_web_sm (requirements-platform.txt)", file=sys.stderr)
        return 2

    mode = "rules+ner" if args.ner else "rules"
    results, manifest = run(args.chunker, args.skip_public, ner.find_names if args.ner else None)
    report = summary(results, args.chunker, mode)
    report["public_top_redacted_names"] = {
        doc_id: doc["top_redacted_names"] for doc_id, doc in manifest.items() if doc.get("top_redacted_names")
    }
    found = problems(results, report)
    report["problems"] = found
    args.out.mkdir(parents=True, exist_ok=True)
    suffix = ("-ner" if args.ner else "") + ("-hotel-only" if args.skip_public else "")
    target = args.out / f"ingest-{args.chunker}{suffix}.json"
    target.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")

    pii_stats = report["pii_recall_planted"]
    print(f"{report['indexed']}/{report['documents']} indexed, {report['chunks']} chunks ({args.chunker})")
    print(f"PII ({mode}, planted values): {pii_stats['caught']}/{pii_stats['total']} {pii_stats['per_type']}")
    redacted = {r.doc_id: r.redactions for r in results if r.meta and r.meta.tenant == "public"}
    print(f"redactions in public documents (over-redaction): {redacted}")
    for doc_id, names in report["public_top_redacted_names"].items():
        print(f"  most redacted as names in {doc_id}: {names}")
    print(f"injection flags on: {report['injection']['documents_with_flags']}")
    gold = report["gold_spans_dev"]
    print(
        f"dev gold spans reachable after parse+redact+chunk: {gold['checked'] - len(gold['unreachable'])}/"
        f"{gold['checked']} {gold['unreachable']}"
    )
    print(f"report: {target.as_posix()}")
    for problem in found:
        print(f"FAIL  {problem}", file=sys.stderr)
    return 1 if found else 0


if __name__ == "__main__":
    raise SystemExit(main())
