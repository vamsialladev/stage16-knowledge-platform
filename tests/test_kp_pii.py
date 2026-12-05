from __future__ import annotations

import pytest

from kplatform import pii


def kinds(text: str) -> list[tuple[str, str]]:
    return [(span.kind, text[span.start : span.end]) for span in pii.find_spans(text)]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("mail priya.raman@beachresort-staff.example now", ("email", "priya.raman@beachresort-staff.example")),
        ("call (305) 555-0142 today", ("phone", "(305) 555-0142")),
        ("call +1 828 555 0199 today", ("phone", "+1 828 555 0199")),
        ("call 612-555-0123 today", ("phone", "612-555-0123")),
        ("call +44 20 7946 0958 today", ("phone", "+44 20 7946 0958")),
        ("card ending 4111 1111 1111 1111 was refunded", ("card", "4111 1111 1111 1111")),
        ("date of birth on file: 1998-03-07.", ("date_of_birth", "1998-03-07")),
        ("DOB 3/7/1998", ("date_of_birth", "3/7/1998")),
        ("(employee no. E-40417) slipped", ("employee_id", "E-40417")),
        ("Lifeguard Daniel Okafor reported", ("name", "Daniel Okafor")),
        ("A guest, Mr. Tomasz Kowalczyk, reported", ("name", "Tomasz Kowalczyk")),
        ("HR lead: Grace Abernathy, by phone", ("name", "Grace Abernathy")),
        ("3/2 from Dana: early check in", ("name", "Dana")),
        ("Call Thandiwe Zielinski at (773) 555-0128 if late.", ("name", "Thandiwe Zielinski")),
        ("Text Wen on wen.o@staff-mail.example today", ("name", "Wen")),
        ("Paulina said the ice machine was leaking.", ("name", "Paulina")),
        ("The dryer broke. Joaquin told the night audit.", ("name", "Joaquin")),
    ],
)
def test_each_detector_finds_its_value(text: str, expected: tuple[str, str]) -> None:
    assert expected in kinds(text)


def test_card_numbers_must_pass_luhn() -> None:
    assert pii.luhn_ok("4111111111111111")
    assert not pii.luhn_ok("4111111111111112")
    assert kinds("order 4111 1111 1111 1112 shipped") == []


def test_a_found_name_is_also_redacted_where_it_appears_alone() -> None:
    text = "Lifeguard Daniel Okafor felt ill. Daniel's date of birth is on file. Okafor returned."
    redacted = pii.redact(text)
    assert "Daniel" not in redacted.text and "Okafor" not in redacted.text
    assert redacted.counts["name"] == 3


@pytest.mark.parametrize(
    "text",
    [
        "refunded $30 by the Manager on Duty.",
        "# Guest Handbook - Beach Resort",
        "Gold and Platinum Guest Rewards members",
        "a night auditor was rude",
        "Section 3-501.14 Cooling. Cooked food at 57oC",
        "Spaced not more than 1 millimeter; 7.5 centimeters (3 inches)",
        "the pool attendant on duty",
        "Call Maintenance at extension 4",  # no number or address after "at": not a contact
        "The manager said no.",  # "said" after an article, not a name
        "Food Safety said so, and food safety matters.",  # the document writes the words in lowercase too
        "the guest asked Housekeeping said nothing",  # mid-sentence: not a sentence opener
    ],
)
def test_ordinary_hotel_and_code_text_is_left_alone(text: str) -> None:
    assert kinds(text) == []


def test_a_department_before_a_number_is_not_a_name() -> None:
    assert kinds("Call Front Desk at (305) 555-0100.") == [("phone", "(305) 555-0100")]


def test_table_columns_split_over_lines_are_not_phone_numbers() -> None:
    assert kinds("Flow rate\n600\n800\n1000\ngallons") == []


def test_a_capitalised_term_the_document_also_writes_in_lowercase_is_not_a_name() -> None:
    text = "4.1 Lifeguard Supervisor Training\nThe lifeguard supervisor completes training each year."
    assert kinds(text) == []
    assert ("name", "Daniel Okafor") in kinds("Lifeguard Daniel Okafor fell. The supervisor called.")


def test_email_addresses_do_not_make_a_person_an_ordinary_word() -> None:
    text = "HR lead: Grace Abernathy, grace.abernathy@lakeview-staff.example"
    assert ("name", "Grace Abernathy") in kinds(text)


def test_redaction_uses_typed_placeholders_and_counts_only() -> None:
    text = "Payroll: Samuel Ortiz, s.ortiz@lakeview-staff.example, (612) 555-0123, employee no. L-2201."
    redacted = pii.redact(text)
    assert redacted.text == "Payroll: [NAME], [EMAIL], [PHONE], employee no. [EMPLOYEE_ID]."
    assert redacted.counts == {"name": 1, "email": 1, "phone": 1, "employee_id": 1}


def test_an_optional_name_finder_adds_names_the_rules_miss() -> None:
    text = "Yesterday Rosalind Pike fixed the boiler."

    def finder(source: str) -> list[tuple[int, int]]:
        start = source.index("Rosalind")
        return [(start, start + len("Rosalind Pike"))]

    assert "Rosalind" in pii.redact(text).text
    assert pii.redact(text, finder).text == "Yesterday [NAME] fixed the boiler."


def _finder_for(*names: str):
    def finder(source: str) -> list[tuple[int, int]]:
        found = []
        for name in names:
            start = source.find(name)
            if start >= 0:
                found.append((start, start + len(name)))
        return found

    return finder


def test_model_names_that_the_document_also_writes_in_lowercase_are_ordinary_words() -> None:
    # CI run 47423298644: model guesses like these, spread to every later use, gave 30,522 "names" in the Food Code.
    text = "Food Establishment permits. A food establishment shall post the permit. Contact Food Establishment staff."
    redacted = pii.redact(text, _finder_for("Food Establishment"))
    assert "[NAME]" not in redacted.text


def test_model_names_must_look_like_names() -> None:
    text = "See FOOD CODE 3-501.14 before cooling."
    assert pii.redact(text, _finder_for("FOOD CODE", "3-501.14")).counts == {}


def test_only_full_model_names_spread_to_lone_uses() -> None:
    text = "Ask Nadia Volkov. Volkov keeps the keys. Celsius readings are logged; Celsius is the unit."
    redacted = pii.redact(text, _finder_for("Nadia Volkov", "Celsius"))
    # The two-word name spreads to "Volkov"; the one-word guess is redacted where found, nowhere else.
    assert redacted.text == "Ask [NAME]. [NAME] keeps the keys. [NAME] readings are logged; Celsius is the unit."


def test_overlapping_detections_become_one_placeholder() -> None:
    spans = pii._merge([pii.Span("name", 0, 5), pii.Span("email", 3, 9), pii.Span("phone", 20, 25)])
    assert spans == [pii.Span("name", 0, 9), pii.Span("phone", 20, 25)]
