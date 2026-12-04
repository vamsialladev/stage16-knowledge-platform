from __future__ import annotations

import itertools

import pytest

from kplatform import chunking


def test_fixed_windows_are_800_with_100_overlap() -> None:
    text = "".join(chr(ord("a") + i % 26) for i in range(2000))
    chunks = chunking.fixed_chunks(text)
    assert [len(c.text) for c in chunks] == [800, 800, 600]
    assert chunks[0].text[-100:] == chunks[1].text[:100]
    assert [c.ordinal for c in chunks] == [0, 1, 2]


def test_fixed_windows_refuse_overlap_at_least_size() -> None:
    with pytest.raises(ValueError):
        chunking.fixed_chunks("abc", size=10, overlap=10)


def test_fixed_windows_of_empty_text() -> None:
    assert chunking.fixed_chunks("   ") == []


MARKDOWN = """# Beach Resort - Property Policies

## Pets
Dogs are welcome up to 40 lbs. Pet fee is $75 per stay (non-refundable).

## Pool and Beach
The rooftop pool is open 7:00 AM to 10:00 PM.
"""


def test_markdown_sections_keep_their_path() -> None:
    chunks = chunking.structure_chunks(MARKDOWN)
    assert [c.section for c in chunks] == [
        ("Beach Resort - Property Policies", "Pets"),
        ("Beach Resort - Property Policies", "Pool and Beach"),
    ]
    assert chunks[0].text.startswith("# Beach Resort - Property Policies\n\n## Pets\nDogs")  # thin title joined
    assert chunks[1].embed_text().startswith("Beach Resort - Property Policies > Pool and Beach\n## Pool")


FOOD_CODE = """4-402 Installation
4-402.11 Fixed Equipment, Spacing or Sealing.
(A) EQUIPMENT that is fixed because it is not EASILY MOVABLE shall be installed so that it is spaced.
4-402.12 Fixed Equipment, Elevation or Sealing.
(A) Except as specified, floor-mounted EQUIPMENT shall be SEALED to the floor or elevated on legs.
4-5  Maintenance and Operation
4-501 Equipment
4-501.11 Good Repair and Proper Adjustment.
(A) EQUIPMENT shall be maintained in a state of repair.
"""


def test_food_code_headings_nest_by_number() -> None:
    sections = [c.section for c in chunking.structure_chunks(FOOD_CODE)]
    assert sections == [
        ("4-402 Installation", "4-402.11 Fixed Equipment, Spacing or Sealing"),
        ("4-402 Installation", "4-402.12 Fixed Equipment, Elevation or Sealing"),
        ("4-5 Maintenance and Operation", "4-501 Equipment", "4-501.11 Good Repair and Proper Adjustment"),
    ]


MAHC = """4.9.1.7.3 Indoor Aquatic Facility Access
4.9.1.7.3.1A Floor Slope   Where a door must be installed in a wall between an EQUIPMENT ROOM and an INDOOR
AQUATIC FACILITY, the floor shall slope back into the EQUIPMENT ROOM.
4.9.1.7.3.1.1 Four Inches Exception:  This requirement may be met by a floor at least 4 inches below.
"""


def test_mahc_headings_carry_body_text_on_the_same_line() -> None:
    chunks = chunking.structure_chunks(MAHC)
    assert [c.section[-1] for c in chunks] == ["4.9.1.7.3.1 Floor Slope", "4.9.1.7.3.1.1 Four Inches Exception"]
    assert chunks[0].section[0] == "4.9.1.7.3 Indoor Aquatic Facility Access"
    assert "the floor shall slope" in chunks[0].text


def test_a_lowercase_number_line_is_not_a_heading() -> None:
    chunks = chunking.structure_chunks("1.1 Scope\nThe code applies.\n7.5 centimeters (3 inches) if the table is low.")
    assert len(chunks) == 1 and chunks[0].section == ("1.1 Scope",)


def test_text_without_headings_is_one_section_split_at_the_cap() -> None:
    sentence = "The ice machine on the second floor is broken today. "
    chunks = chunking.structure_chunks(sentence * 60, cap=300)
    assert len(chunks) > 1
    assert all(len(c.text) <= 300 for c in chunks)
    assert all(c.section == () for c in chunks)


def test_long_sections_overlap_by_one_sentence() -> None:
    text = " ".join(f"Sentence number {i} is here." for i in range(40))
    pieces = chunking.split_long(text, 200)
    assert all(len(piece) <= 200 for piece in pieces)
    for first, second in itertools.pairwise(pieces):
        assert first.rsplit(". ", 1)[-1].rstrip(".") in second


def test_a_single_overlong_sentence_is_split_on_words() -> None:
    pieces = chunking.split_long("word " * 200, 100)
    assert all(len(piece) <= 100 for piece in pieces) and len(pieces) >= 10


def test_an_empty_document_gives_no_chunks() -> None:
    assert chunking.structure_chunks("\n\n  \n") == []
