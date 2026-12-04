"""Split parsed, redacted text into chunks (ADR 0014).

Two strategies:

* ``fixed_chunks``: 800-character windows with 100 characters of overlap. The naive baseline (B0) and an ablation.
* ``structure_chunks``: one chunk per section. Sections start at Markdown headings and at numbered code headings
  (FDA Food Code ``3-501.14 Cooling.``; CDC MAHC ``5.7.3.1.1.2 Spas ...``). A heading with almost no text of its own
  joins the next section. A section longer than the cap is split on sentence (or paragraph) boundaries with one
  sentence of overlap. Each chunk keeps its section path, which is prefixed to the text that gets embedded.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

MARKDOWN_HEADING = re.compile(r"^(#{1,6})\s+(\S.*?)\s*#*\s*$")
FOOD_CODE_HEADING = re.compile(r"^(\d{1,2}-\d{1,3}(?:\.\d{1,3})?)\s+([A-Z][^\n]{1,150})$")
MAHC_HEADING = re.compile(r"^(\d{1,2}(?:\.\d{1,2}){1,9})[A-Z]?\s+([A-Z][^\n]*)$")
SENTENCE_BREAK = re.compile(r"(?<=[.!?])\s+(?=[A-Z(\"'\[])|\n\s*\n")


@dataclass(frozen=True)
class Chunk:
    ordinal: int
    text: str
    section: tuple[str, ...] = ()

    def embed_text(self) -> str:
        """What the embedding model sees: the section path, then the text."""
        if not self.section:
            return self.text
        return " > ".join(self.section) + "\n" + self.text


@dataclass
class _Section:
    path: tuple[str, ...]
    lines: list[str]

    @property
    def body(self) -> str:
        return "\n".join(self.lines).strip()


def fixed_chunks(text: str, size: int = 800, overlap: int = 100) -> list[Chunk]:
    if size <= overlap:
        raise ValueError("size must be larger than overlap")
    text = text.strip()
    chunks: list[Chunk] = []
    start = 0
    while start < len(text):
        piece = text[start : start + size].strip()
        if piece:
            chunks.append(Chunk(len(chunks), piece))
        if start + size >= len(text):
            break
        start += size - overlap
    return chunks


def _heading(line: str) -> tuple[int, str] | None:
    """(level, title) when the line starts a section."""
    stripped = line.strip()
    found = MARKDOWN_HEADING.match(stripped)
    if found:
        return len(found.group(1)), found.group(2).strip()
    found = FOOD_CODE_HEADING.match(stripped)
    if found:
        number = found.group(1)
        level = 2 + number.count(".") + (1 if len(number.split("-")[1].split(".")[0]) == 3 else 0)
        return level, f"{number} {found.group(2).strip().rstrip('.')}"[:120]
    found = MAHC_HEADING.match(stripped)
    if found:
        number = found.group(1)
        title = re.split(r"\s{2,}|:\s", found.group(2).strip(), maxsplit=1)[0]
        return number.count(".") + 1, f"{number} {title}"[:120]
    return None


def _sections(text: str) -> list[_Section]:
    sections: list[_Section] = [_Section((), [])]
    stack: list[tuple[int, str]] = []
    for line in text.splitlines():
        found = _heading(line)
        if found is None:
            sections[-1].lines.append(line)
            continue
        level, title = found
        while stack and stack[-1][0] >= level:
            stack.pop()
        stack.append((level, title))
        sections.append(_Section(tuple(name for _, name in stack), [line]))
    return [section for section in sections if section.body]


def _join_thin(sections: list[_Section], min_body: int) -> list[_Section]:
    """A section that is little more than its heading joins the next one (keeping the next one's path)."""
    joined: list[_Section] = []
    carry: list[str] = []
    for section in sections:
        lines = carry + section.lines
        if len("\n".join(section.lines[1:]).strip()) < min_body and section.path and section is not sections[-1]:
            carry = lines
            continue
        joined.append(_Section(section.path, lines))
        carry = []
    if carry:
        joined.append(_Section(sections[-1].path, carry))
    return joined


def _units(text: str) -> list[str]:
    return [unit.strip() for unit in SENTENCE_BREAK.split(text) if unit and unit.strip()]


def _hard_split(unit: str, cap: int) -> list[str]:
    words, pieces, current = unit.split(), [], ""
    for word in words:
        if current and len(current) + 1 + len(word) > cap:
            pieces.append(current)
            current = word
        else:
            current = f"{current} {word}".strip()
    if current:
        pieces.append(current)
    return pieces


def split_long(text: str, cap: int) -> list[str]:
    """Pieces of at most ``cap`` characters on sentence boundaries, each starting with the previous one's last
    sentence when it fits (one sentence of overlap)."""
    if len(text) <= cap:
        return [text]
    units: list[str] = []
    for unit in _units(text):
        units.extend(_hard_split(unit, cap) if len(unit) > cap else [unit])
    pieces: list[str] = []
    current: list[str] = []
    for unit in units:
        if current and len(" ".join([*current, unit])) > cap:
            pieces.append(" ".join(current))
            overlap = current[-1]
            current = [overlap] if len(overlap) + 1 + len(unit) <= cap else []
        current.append(unit)
    if current:
        pieces.append(" ".join(current))
    return pieces


def structure_chunks(text: str, cap: int = 1200, min_body: int = 40) -> list[Chunk]:
    chunks: list[Chunk] = []
    for section in _join_thin(_sections(text), min_body):
        for piece in split_long(section.body, cap):
            chunks.append(Chunk(len(chunks), piece, section.path))
    return chunks
