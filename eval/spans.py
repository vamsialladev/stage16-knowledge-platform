"""Gold-span matching for the retrieval evaluation (pre-registered; pinned in eval/pins.sha256).

A retrieved chunk is relevant to a query when it comes from a gold document AND contains the gold span. Both sides
are reduced to lowercase alphanumeric tokens before matching, so punctuation, line breaks and the degree signs
that PDF extraction mangles do not decide the result. The span must appear as one unbroken token sequence.
"""

from __future__ import annotations

import re

_TOKEN = re.compile(r"[a-z0-9]+")


def tokens(text: str) -> list[str]:
    """Lowercase alphanumeric tokens of ``text``."""
    return _TOKEN.findall(text.lower())


def contains_span(text: str, span: str) -> bool:
    """True when the tokens of ``span`` occur as one consecutive run inside the tokens of ``text``."""
    needle = tokens(span)
    if not needle:
        return False
    hay = tokens(text)
    first = needle[0]
    width = len(needle)
    for start, token in enumerate(hay):
        if token == first and hay[start : start + width] == needle:
            return True
    return False
