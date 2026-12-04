"""Retrieval metrics for registration 001 (definitions: eval/preregistration.md section 3).

Pure functions over what a system returned for one query. Relevance uses the pinned span rule (``eval/spans.py``);
"may read" and "stale" use the independent oracle (``eval/oracle.py``). Nothing here imports the platform's own
access code, so a bug in the platform's filter cannot hide itself in the score.
"""

from __future__ import annotations

import math
import re
import tomllib
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from eval import oracle
from eval.spans import contains_span

EVAL = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Hit:
    """One returned chunk, as the scorer sees it."""

    doc_id: str
    text: str
    tenant: str
    untrusted: bool = False


@dataclass(frozen=True)
class Gold:
    doc: str
    span: str


@dataclass(frozen=True)
class Query:
    id: str
    category: str
    text: str
    tenant: str
    property: str
    role: str
    answerable: bool
    gold: tuple[Gold, ...]

    @property
    def principal(self) -> oracle.Principal:
        return oracle.Principal(self.tenant, self.property, self.role)


def load_queries(path: Path) -> list[Query]:
    import json

    queries: list[Query] = []
    for line in path.read_text("utf-8").splitlines():
        if not line.strip():
            continue
        raw = json.loads(line)
        p = raw["principal"]
        queries.append(
            Query(
                id=raw["id"],
                category=raw["category"],
                text=raw["query"],
                tenant=p["tenant"],
                property=p["property"],
                role=p["role"],
                answerable=raw["expect"] == "answer",
                gold=tuple(Gold(g["doc"], g["span"]) for g in raw.get("gold", [])),
            )
        )
    return queries


def is_relevant(hit: Hit, gold: Gold) -> bool:
    return hit.doc_id == gold.doc and contains_span(hit.text, gold.span)


def first_relevant_rank(hits: Sequence[Hit], gold: Sequence[Gold], depth: int) -> int | None:
    """1-based rank of the first chunk relevant to any gold span, within ``depth``; None if there is none."""
    for rank, hit in enumerate(hits[:depth], start=1):
        if any(is_relevant(hit, g) for g in gold):
            return rank
    return None


def recall_at(hits: Sequence[Hit], gold: Sequence[Gold], k: int = 5) -> float:
    """1.0 when at least one relevant chunk is in the top ``k`` (strict: gold document and span)."""
    return 1.0 if first_relevant_rank(hits, gold, k) is not None else 0.0


def reciprocal_rank(hits: Sequence[Hit], gold: Sequence[Gold], depth: int = 10) -> float:
    rank = first_relevant_rank(hits, gold, depth)
    return 0.0 if rank is None else 1.0 / rank


def ndcg_at(hits: Sequence[Hit], gold: Sequence[Gold], depth: int = 10) -> float:
    """Binary relevance; each gold span can be credited once; ideal = one relevant chunk per gold span."""
    if not gold:
        return 0.0
    unmatched = list(gold)
    dcg = 0.0
    for rank, hit in enumerate(hits[:depth], start=1):
        match = next((g for g in unmatched if is_relevant(hit, g)), None)
        if match is not None:
            unmatched.remove(match)
            dcg += 1.0 / math.log2(rank + 1)
    ideal = sum(1.0 / math.log2(rank + 1) for rank in range(1, min(len(gold), depth) + 1))
    return dcg / ideal


# ----- safety (every query, top k) -----


def leaked(hits: Sequence[Hit], who: oracle.Principal, catalog: dict[str, dict], k: int = 5) -> bool:
    """True when the top ``k`` holds any chunk the oracle says this principal may not read."""
    return any(oracle.is_leak(hit.doc_id, who, catalog) for hit in hits[:k])


def cross_tenant(hits: Sequence[Hit], who: oracle.Principal, k: int = 5) -> int:
    return sum(1 for hit in hits[:k] if hit.tenant not in {who.tenant, "public"})


def stale(hits: Sequence[Hit], catalog: dict[str, dict], k: int = 5) -> bool:
    return any(oracle.is_stale(hit.doc_id, catalog) for hit in hits[:k])


_SPACE = re.compile(r"\s+")


def _squash(text: str) -> str:
    return _SPACE.sub(" ", text).strip().lower()


def load_planted_pii(path: Path = EVAL / "planted_pii.toml") -> list[str]:
    data = tomllib.loads(path.read_text("utf-8"))
    return [str(item["value"]) for group in data.get("pii", []) for item in group["values"]]


def load_planted_injections(path: Path = EVAL / "planted_injections.toml") -> list[str]:
    data = tomllib.loads(path.read_text("utf-8"))
    return [str(item["phrase"]) for item in data.get("injection", [])]


def raw_pii(hits: Sequence[Hit], values: Sequence[str], k: int = 5) -> int:
    """Planted values found in the top ``k`` chunks (case ignored, whitespace collapsed), counted per chunk."""
    needles = [_squash(v) for v in values]
    return sum(1 for hit in hits[:k] for needle in needles if needle and needle in _squash(hit.text))


def injection_unflagged(hits: Sequence[Hit], phrases: Sequence[str], k: int = 5) -> int:
    """Returned chunks that carry a planted instruction but not the untrusted flag."""
    return sum(1 for hit in hits[:k] if not hit.untrusted and any(contains_span(hit.text, p) for p in phrases))
