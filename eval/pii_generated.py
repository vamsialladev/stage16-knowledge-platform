"""Generated synthetic personal-data records for measuring PII recall (mark G3), seeded and reproducible.

Every value is invented: names are combinations from the short lists below, emails use ``.example`` domains, phones
use the reserved 555-01xx range, cards are generated test numbers that pass the Luhn check. Half of the templates
carry no cue word (no "Mr.", no role word), so only the NER model can find those names. The templates were written
before the NER model was run on them (2026-12-04) and are not tuned afterwards; a new template set is a new file.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

SEED = 16
FIRST = (
    "Amara", "Bogdan", "Chiara", "Dmitri", "Esperanza", "Farid", "Greta", "Hiroshi", "Ifeoma", "Joaquin",
    "Katarzyna", "Liam", "Meera", "Nikolai", "Oluwaseun", "Paulina", "Quentin", "Rosalind", "Sanjay", "Thandiwe",
    "Ulrich", "Valentina", "Wen", "Ximena", "Yusuf", "Zofia",
)  # fmt: skip
LAST = (
    "Achterberg", "Brennan", "Castellanos", "Dlamini", "Eriksen", "Fitzgerald", "Gallagher", "Haddad", "Ishikawa",
    "Jankowski", "Kowalski", "Lindqvist", "Mbeki", "Nakamura", "Okonkwo", "Petrov", "Quintero", "Rasmussen",
    "Sorensen", "Takahashi", "Underwood", "Vasquez", "Whitaker", "Yamamoto", "Zielinski",
)  # fmt: skip

# {name} {first} {email} {phone} {card} {dob} {emp}
TEMPLATES = (
    # with a cue word the rules know
    "Lifeguard {name} reported a cracked tile on the pool deck.",
    "A guest, Mr. {name}, asked for a late check-out and was refused.",
    "HR lead: {name}, {email}, {phone}.",
    "Housekeeper {name} (employee no. {emp}) found a wallet in room 418.",
    "Payroll: {name}, {email}, employee no. {emp}.",
    "The refund went to the card ending {card} after the complaint.",
    "Date of birth on file: {dob}.",
    # no cue word: names only an NER model can find
    "Yesterday {name} fixed the boiler in the laundry before the morning shift.",
    "{name} will cover the night audit on Friday.",
    "Please thank {name} for staying late during the storm.",
    "The complaint about the noisy party came from {name} in room 302.",
    "{first} said the ice machine on the third floor was leaking again.",
    "Call {name} at {phone} if the delivery is late.",
    "Send the revised rota to {email} by noon.",
    "{name} and {name2} swapped shifts for the wedding weekend.",
    "The lost passport belongs to {name}; reception has it in the safe.",
)


@dataclass(frozen=True)
class Value:
    kind: str
    value: str


@dataclass(frozen=True)
class Record:
    text: str
    values: tuple[Value, ...]


def _card(rng: random.Random) -> str:
    digits = [4] + [rng.randrange(10) for _ in range(14)]
    total = 0
    for index, digit in enumerate(reversed(digits)):
        value = digit * 2 if index % 2 == 0 else digit
        total += value - 9 if value > 9 else value
    digits.append((10 - total % 10) % 10)
    text = "".join(str(d) for d in digits)
    return " ".join(text[i : i + 4] for i in range(0, 16, 4))


def generate(count: int = 200, seed: int = SEED) -> list[Record]:
    rng = random.Random(seed)  # noqa: S311 - reproducible synthetic test data, not security
    records: list[Record] = []
    for index in range(count):
        template = TEMPLATES[index % len(TEMPLATES)]
        first, last = rng.choice(FIRST), rng.choice(LAST)
        first2, last2 = rng.choice(FIRST), rng.choice(LAST)
        fields = {
            "name": f"{first} {last}",
            "name2": f"{first2} {last2}",
            "first": first,
            "email": f"{first.lower()}.{last.lower()}@staff-mail.example",
            "phone": f"({rng.randrange(201, 989)}) 555-01{rng.randrange(10, 100)}",
            "card": _card(rng),
            "dob": f"{rng.randrange(1960, 2004)}-{rng.randrange(1, 13):02d}-{rng.randrange(1, 29):02d}",
            "emp": f"E-{rng.randrange(10000, 99999)}",
        }
        kinds = {
            "name": "name",
            "name2": "name",
            "first": "first_name",
            "email": "email",
            "phone": "phone",
            "card": "card",
            "dob": "date_of_birth",
            "emp": "employee_id",
        }
        used = [key for key in kinds if "{" + key + "}" in template]
        values = tuple(Value(kinds[key], fields[key]) for key in used)
        records.append(Record(template.format(**fields), values))
    return records
