"""Deterministic contact fields: email, phone and name."""

import pytest

from agents.parsing.contacts import find_email, find_emails, find_name, find_phone, find_phones


def test_emails_are_deduplicated_case_insensitively():
    assert find_emails("Jane@Example.com then jane@example.com") == ["Jane@Example.com"]
    assert find_email("no address here") is None


def test_email_like_filenames_are_ignored():
    assert find_emails("logo@2x.png and jane@example.com") == ["jane@example.com"]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Phone: +92 300 1234567", "+92 300 1234567"),
        ("Mobile: 03001234567", "03001234567"),
        ("Tel: +1 (555) 123-4567", "+1 (555) 123-4567"),
        ("Phone: (051) 111-222-333", "(051) 111-222-333"),
        ("Call me at 0300 1234567", "0300 1234567"),
    ],
)
def test_phone_numbers_are_recognised(text, expected):
    assert find_phone(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "CNIC 35202-1234567-1",
        "Roll No: 2023123456",
        "Student ID 2023-1234",
        "2019 - 2023",
        "D.O.B 01-01-2000",
        "Reg. No. NUST-2023-4567",
        "Reference 12345678901",
        "2023123456",
    ],
)
def test_identifiers_and_dates_are_not_phones(text):
    assert find_phones(text) == []


def test_a_bare_run_of_digits_needs_a_label_or_a_leading_zero():
    assert find_phones("2023123456") == []
    assert find_phones("Phone: 2023123456") == []
    assert find_phones("Phone: 03001234567") == ["03001234567"]


def test_labelled_number_is_preferred():
    text = "ID 123456789\nPhone: +92 300 1234567"
    assert find_phones(text)[0] == "+92 300 1234567"


def test_name_from_a_label():
    assert find_name("Name: Aisha Rahman\nEmail: aisha@example.com") == "Aisha Rahman"
    assert find_name("Full Name - José Álvarez") == "José Álvarez"


def test_name_skips_a_title_line_and_contact_lines():
    text = "Curriculum Vitae\njane@example.com\nJane Doe\n+92 300 1234567"
    assert find_name(text) == "Jane Doe"


def test_name_handles_capitalised_and_mixed_case():
    assert find_name("RESUME\nMuhammad Musab Abdullah\nLahore") == "Muhammad Musab Abdullah"
    assert find_name("McDonald, Anne") is None or find_name("McDonald, Anne") == "McDonald, Anne"


def test_name_is_none_when_only_contact_details_are_present():
    assert find_name("jane@example.com\n+92 300 1234567") is None
