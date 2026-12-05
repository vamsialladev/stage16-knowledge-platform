"""Find personal data and replace it with typed placeholders before anything is chunked, embedded or logged (ADR 0007).

Detectors are rules (emails, phone numbers, Luhn-checked card numbers, dates of birth after a cue, employee numbers
after a cue, names after a title, role word or "from <Name>:", names between a contact verb and their own number
or address, names that open a sentence before "said") plus an optional name finder (a small NER model,
added with the database pipeline). Once a full name is found, its first and last names are also redacted where
they appear alone ("Daniel's date of birth").

Only counts per type leave this module; the values themselves are never returned to a caller that logs.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass

PLACEHOLDER = {
    "email": "[EMAIL]",
    "phone": "[PHONE]",
    "card": "[CARD]",
    "date_of_birth": "[DATE_OF_BIRTH]",
    "employee_id": "[EMPLOYEE_ID]",
    "name": "[NAME]",
}

EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
# North American numbers, with or without +1, and E.164 international numbers.
# Separators are a space, dot or hyphen, never a line break: "600\n800\n1000" is a table column (MAHC, CI run
# 47419567837), not a phone number.
PHONE = re.compile(
    r"(?<![\w-])(?:\+1[ .-]?)?(?:\(\d{3}\) ?|\d{3}[ .-])\d{3}[ .-]\d{4}(?![\w-])"
    r"|(?<![\w+])\+(?:[2-9]\d{0,2})[ .-]?\d{2,4}(?:[ .-]?\d{2,4}){2,4}(?!\w)"
)
CARD_CANDIDATE = re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)")
DATE_OF_BIRTH = re.compile(
    r"(?i:date of birth|d\.?o\.?b\.?|born(?: on)?)\b[^0-9\n]{0,25}"
    r"(?P<value>\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{2,4}|\d{1,2} [A-Z][a-z]+ \d{4}|[A-Z][a-z]+ \d{1,2}, \d{4})"
)
EMPLOYEE_ID = re.compile(r"(?i:employee (?:no\.|number|id|#))[:\s]*(?P<value>[A-Z]{1,3}-?\d{3,6})")

_NAME = r"(?P<value>[A-Z][a-z]+(?:[-'][A-Z][a-z]+)?(?:[ \t]+[A-Z][a-z]+(?:[-'][A-Z][a-z]+)?){0,2})"
# "Guest" is not a cue: "Guest Handbook", "Guest Rewards" (seen on the hotel documents, 2026-12-04).
_ROLE_WORDS = (
    r"Mr\.|Mrs\.|Ms\.|Miss|Dr\.|lifeguard|Lifeguard|attendant|Attendant|auditor|housekeeper|"
    r"Housekeeper|lead:|Lead:|Payroll:|payroll:|Contact:|contact:|manager|Manager:"
)
# Cues and names are matched separately, so back-to-back cues ("guest, Mr. Tomasz ...") each get a chance.
NAME_CUE = re.compile(rf"(?:{_ROLE_WORDS})[,:]?\s+")
NAME_AT = re.compile(_NAME)
NAME_FROM_NOTE = re.compile(rf"\bfrom\s+{_NAME}:")
# Tuned on generated seed 17 only (handoff A31, A50), never on the scored seed 16:
# a name between a contact verb and that person's own number or address ("Call Wen Okonkwo at (605) 555-0112"),
NAME_TO_CONTACT = re.compile(
    rf"\b(?:[Cc]all|[Pp]hone|[Rr]ing|[Tt]ext|[Ee]mail|[Cc]ontact)[ \t]+{_NAME}[ \t]+(?:at|on)[ \t]+"
    rf"(?=(?:{PHONE.pattern})|{EMAIL.pattern})"
)
# and a name that opens a sentence and is followed by a reporting verb ("Paulina said the ice machine ...").
NAME_SAID = re.compile(rf"(?:^|(?<=[.!?][ \t])|(?<=[.!?]\n)){_NAME}[ \t]+(?:said|says|told|asked)\b", re.M)
# Capitalised words that follow a cue but are not names.
NOT_NAMES = frozenset(
    {
        "Mr",
        "Mrs",
        "Ms",
        "Miss",
        "Dr",
        "On",
        "Duty",
        "The",
        "A",
        "An",
        "All",
        "Room",
        "Rooms",
        "Services",
        "Service",
        "Relations",
        "Portal",
        "Requests",
        "Request",
        "Contact",
        "Contacts",
        "Leads",
        "Lead",
        "Manager",
        "General",
        "Night",
        "Front",
        "Desk",
        "Pool",
        "Spa",
        "Beach",
        "Mountain",
        "Resort",
        "Lodge",
        "Inn",
        "Wi",
        "Fi",
        "Platinum",
        "Gold",
        "Silver",
        "Members",
        "Member",
    }
)

NameFinder = Callable[[str], Iterable[tuple[int, int]]]


@dataclass(frozen=True)
class Span:
    kind: str
    start: int
    end: int


@dataclass(frozen=True)
class Redaction:
    text: str
    counts: dict[str, int]


def luhn_ok(digits: str) -> bool:
    total = 0
    for index, char in enumerate(reversed(digits)):
        value = int(char)
        if index % 2 == 1:
            value *= 2
            if value > 9:
                value -= 9
        total += value
    return total % 10 == 0


def _value_span(kind: str, match: re.Match[str]) -> Span:
    return Span(kind, match.start("value"), match.end("value"))


def lowercase_words(text: str) -> frozenset[str]:
    """Words the document itself writes in lowercase. A capitalised candidate that also appears in lowercase in the
    same document ("Supervisor" next to "supervisor") is an ordinary word, not a name. Seen on the MAHC, where
    "Lifeguard Supervisor Training" after the "Lifeguard" cue gave 435 false names (CI run 47419567837).
    Email addresses and web addresses are left out: ``priya.raman@...`` must not make "Raman" an ordinary word."""
    prose = re.sub(r"\S+@\S+|https?://\S+|www\.\S+", " ", text)
    return frozenset(re.findall(r"(?<![A-Za-z])[a-z][a-z'-]*", prose))


# A word that can be part of a person's name: a capital, then letters with at least one lowercase ("McDonald",
# "O'Brien", "Okonkwo"); never all capitals ("FOOD", "CFR") and never digits.
NAME_WORD = re.compile(r"[A-Z][A-Za-z'-]*[a-z][A-Za-z'-]*")


def _clean_name(
    text: str, start: int, end: int, ordinary: frozenset[str] = frozenset(), *, strict: bool = False
) -> tuple[int, int] | None:
    """The leading name-like words of a candidate, up to the first non-name word; None if there are none.

    ``strict`` (model-found names) also requires every word to look like a name (``NAME_WORD``)."""
    kept: list[re.Match[str]] = []
    for word in re.finditer(r"\S+", text[start:end]):
        bare = word.group(0).strip(".,:;'")
        if bare in NOT_NAMES or bare.lower() in ordinary:
            break
        if strict and not NAME_WORD.fullmatch(bare):
            break
        kept.append(word)
    if not kept:
        return None
    return start + kept[0].start(), start + kept[-1].end()


def find_rule_spans(text: str, ordinary: frozenset[str] | None = None) -> list[Span]:
    spans: list[Span] = [Span("email", m.start(), m.end()) for m in EMAIL.finditer(text)]
    spans += [_value_span("date_of_birth", m) for m in DATE_OF_BIRTH.finditer(text)]
    spans += [_value_span("employee_id", m) for m in EMPLOYEE_ID.finditer(text)]
    for match in CARD_CANDIDATE.finditer(text):
        digits = re.sub(r"\D", "", match.group(0))
        if 13 <= len(digits) <= 19 and luhn_ok(digits):
            spans.append(Span("card", match.start(), match.end()))
    spans += [Span("phone", m.start(), m.end()) for m in PHONE.finditer(text)]
    candidates = [NAME_AT.match(text, cue.end()) for cue in NAME_CUE.finditer(text)]
    candidates += list(NAME_FROM_NOTE.finditer(text))
    candidates += list(NAME_TO_CONTACT.finditer(text))
    candidates += list(NAME_SAID.finditer(text))
    ordinary = lowercase_words(text) if ordinary is None else ordinary
    for match in candidates:
        if match is None:
            continue
        cleaned = _clean_name(text, match.start("value"), match.end("value"), ordinary)
        if cleaned:
            spans.append(Span("name", *cleaned))
    return spans


def _name_parts(text: str, spans: list[Span]) -> list[Span]:
    """Every later lone use of a found name's parts ("Daniel's", "Raman")."""
    parts = {
        word for span in spans if span.kind == "name" for word in text[span.start : span.end].split() if len(word) > 2
    }
    found: list[Span] = []
    for part in sorted(parts):
        for match in re.finditer(rf"\b{re.escape(part)}\b", text):
            found.append(Span("name", match.start(), match.end()))
    return found


def _merge(spans: list[Span]) -> list[Span]:
    """Overlapping spans become one; the earlier-starting (then longer) span's type wins."""
    merged: list[Span] = []
    for span in sorted(spans, key=lambda s: (s.start, -(s.end - s.start))):
        if merged and span.start < merged[-1].end:
            last = merged[-1]
            merged[-1] = Span(last.kind, last.start, max(last.end, span.end))
        else:
            merged.append(span)
    return merged


def find_spans(text: str, name_finder: NameFinder | None = None) -> list[Span]:
    """Rule spans, then model-found names under the same "ordinary word" filter as the rules (CI run 47423298644:
    without it the model's guesses on the FDA Food Code, spread to every later use, gave 30,522 "names"). Only
    rule-found names and model-found names of two or more words are spread to their lone parts."""
    ordinary = lowercase_words(text)
    spans = find_rule_spans(text, ordinary)
    spread = list(spans)
    if name_finder is not None:
        for start, end in name_finder(text):
            cleaned = _clean_name(text, start, end, ordinary, strict=True)
            if cleaned:
                span = Span("name", *cleaned)
                spans.append(span)
                if len(text[span.start : span.end].split()) > 1:
                    spread.append(span)
    spans += _name_parts(text, spread)
    return _merge(spans)


def redact(text: str, name_finder: NameFinder | None = None) -> Redaction:
    spans = find_spans(text, name_finder)
    pieces: list[str] = []
    cursor = 0
    for span in spans:
        pieces.append(text[cursor : span.start])
        pieces.append(PLACEHOLDER[span.kind])
        cursor = span.end
    pieces.append(text[cursor:])
    return Redaction("".join(pieces), dict(Counter(span.kind for span in spans)))
