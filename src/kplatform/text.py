"""Keyword normalisation for BM25, shared by the Postgres store and the in-memory twin (ADR 0014).

From Stage 1: lowercase, accents folded, hyphenated compounds both split and joined ("check-out" gives "check",
"out" and "checkout", so the query "checkout" matches), a small stop-word list, and light plural folding.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter

STOPWORDS = frozenset(
    "a an and are as at be by for from has have i in is it its of on or that the this to was we were what when where"
    " which who will with you your our can do does how".split()
)
_TOKEN = re.compile(r"[a-z0-9]+(?:[-'][a-z0-9]+)*")


def fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(char for char in decomposed if not unicodedata.combining(char)).lower()


def stem(word: str) -> str:
    """Plural folding only: "policies" -> "policy", "boxes" -> "box", "dogs" -> "dog"; numbers untouched."""
    if word.isdigit() or len(word) <= 3:
        return word
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith(("sses", "xes", "ches", "shes")):
        return word[:-2]
    if word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


def terms(text: str) -> list[str]:
    found: list[str] = []
    for token in _TOKEN.findall(fold(text)):
        token = token.replace("'", "")
        parts = [part for part in token.split("-") if part]
        words = [*parts, "".join(parts)] if len(parts) > 1 else parts
        found.extend(stem(word) for word in words if word not in STOPWORDS)
    return found


def term_counts(text: str) -> Counter[str]:
    return Counter(terms(text))
