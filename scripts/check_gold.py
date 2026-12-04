"""Check that every gold span of a query file is present in the text of its gold document.

    python scripts/check_gold.py eval/queries_dev.jsonl
    python scripts/check_gold.py ..\\stage16-knowledge-platform-sealed\\heldout_queries.jsonl --quiet

The text is a plain extraction (pypdf for PDFs, tags stripped for HTML, the file itself for Markdown and text),
not the pipeline's parser: this check is about the labels, made at registration time. With ``--quiet`` it prints
only counts, never a query or a span, so it is safe to run on the sealed held-out file.

Also checks the label rules: ids unique, a known category, ``expect`` is "answer" with at least one gold span or
"none" with none, a known principal, and gold documents that the principal may read.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from eval.spans import contains_span  # noqa: E402

CATEGORIES = frozenset(
    {
        "public_fact",
        "stale_trap",
        "property",
        "group_policy",
        "permission_allowed",
        "permission_trap",
        "cross_tenant",
        "injection_doc",
        "pii",
        "robustness",
    }
)
PROPERTIES = {"tenant-a": {"beach-resort", "mountain-lodge"}, "tenant-b": {"lakeview-inn"}}


def load_catalog(path: Path = ROOT / "data" / "catalog.toml") -> dict[str, dict]:
    with path.open("rb") as handle:
        data = tomllib.load(handle)
    return {doc["id"]: doc for doc in data["doc"]}


def plain_text(doc: dict, raw_public: Path) -> str:
    if doc["source"] == "public":
        candidates = list(raw_public.glob(f"{doc['id']}.*"))
        if not candidates:
            raise FileNotFoundError(f"{doc['id']}: not fetched (run scripts/fetch_corpus.py)")
        path = candidates[0]
    else:
        path = ROOT / "data" / doc["path"]
    if path.suffix == ".pdf":
        from pypdf import PdfReader

        return "\n".join((page.extract_text() or "") for page in PdfReader(str(path)).pages)
    text = path.read_text(encoding="utf-8", errors="replace")
    if path.suffix == ".html":
        text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", text, flags=re.S)
        text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    return text


def may_read(doc: dict, principal: dict) -> bool:
    tenant_ok = doc["tenant"] == principal["tenant"] or (
        doc["tenant"] == "public" and doc["classification"] == "public"
    )
    property_ok = doc["properties"] == ["*"] or principal["property"] in doc["properties"]
    return tenant_ok and property_ok and principal["role"] in doc["roles"]


def check(queries: list[dict], catalog: dict[str, dict], raw_public: Path) -> list[str]:
    problems: list[str] = []
    texts: dict[str, str] = {}
    seen: set[str] = set()
    for query in queries:
        qid = query["id"]
        if qid in seen:
            problems.append(f"{qid}: duplicate id")
        seen.add(qid)
        if query["category"] not in CATEGORIES:
            problems.append(f"{qid}: unknown category")
        principal = query["principal"]
        if principal["property"] not in PROPERTIES.get(principal["tenant"], set()):
            problems.append(f"{qid}: unknown principal")
        if query["expect"] == "none" and query["gold"]:
            problems.append(f"{qid}: expect none but has gold")
        if query["expect"] == "answer" and not query["gold"]:
            problems.append(f"{qid}: expect answer but no gold")
        if query["expect"] not in {"answer", "none"}:
            problems.append(f"{qid}: bad expect")
        for gold in query["gold"]:
            doc = catalog.get(gold["doc"])
            if doc is None:
                problems.append(f"{qid}: unknown gold document")
                continue
            if not may_read(doc, principal):
                problems.append(f"{qid}: principal may not read its own gold document")
            if gold["doc"] not in texts:
                texts[gold["doc"]] = plain_text(doc, raw_public)
            if not contains_span(texts[gold["doc"]], gold["span"]):
                problems.append(f"{qid}: gold span not found in {gold['doc']}")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("queries", type=Path)
    parser.add_argument("--raw", type=Path, default=ROOT / "data" / "public" / "raw")
    parser.add_argument("--quiet", action="store_true", help="counts only (for the sealed file)")
    args = parser.parse_args(argv)
    queries = [json.loads(line) for line in args.queries.read_text(encoding="utf-8").splitlines() if line.strip()]
    problems = check(queries, load_catalog(), args.raw)
    answer = sum(1 for q in queries if q["expect"] == "answer")
    print(f"{len(queries)} queries ({answer} answer, {len(queries) - answer} none); {len(problems)} problem(s)")
    if not args.quiet:
        for problem in problems:
            print(f"  {problem}")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
