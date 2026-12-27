"""Phone numbers as people type them, in the Philippines, the US and the UK."""

import pytest

from app.domains.business_discovery.normalization import normalize_local_phone, phone_readings
from app.domains.chatbot.guardrails import extract_contact
from app.domains.geo.phones import example_mobile, misread_as_home


@pytest.mark.parametrize(("country", "text", "typed", "stored"), [
    ("PH", "Hi, I'm Maria, 0917 123 4567 po", "0917 123 4567", "639171234567"),
    ("US", "I'm Ann, call me at (217) 555-0142 please", "(217) 555-0142", "12175550142"),
    ("US", "217.555.0142", "217.555.0142", "12175550142"),
    ("US", "1-217-555-0142 x12", "1-217-555-0142", "12175550142"),
    ("GB", "It's 0117 496 0123 or bob@example.com", "0117 496 0123", "441174960123"),
    ("GB", "text 07700 900123 thanks", "07700 900123", "447700900123"),
    ("GB", "+44 (0)117 496 0123", "+44 (0)117 496 0123", "441174960123"),
    ("AU", "0412 345 678", "0412 345 678", "61412345678"),
    # A visitor from another country who writes theirs in full.
    ("US", "+44 117 496 0123", "+44 117 496 0123", "441174960123"),
    ("PH", "+1 217 555 0142", "+1 217 555 0142", "12175550142"),
    ("GB", "+63 917 123 4567", "+63 917 123 4567", "639171234567"),
])
def test_a_visitors_number_is_found_and_read_by_the_business_country(country, text, typed, stored):
    assert extract_contact(text, country)["phone"] == typed
    assert normalize_local_phone(typed, country) == stored


@pytest.mark.parametrize("country", ["PH", "US", "GB"])
@pytest.mark.parametrize("text", ["Is 12/24/2026 at 10:30 free?", "My budget is 1,200 to 1500", "order 20261224",
                                  "write to 2175550142@example.com", "Do you open at 9?", "555-0142"])
def test_dates_prices_and_half_numbers_are_not_phone_numbers(country, text):
    assert "phone" not in extract_contact(text, country)


def test_a_saved_number_reads_the_same_again():
    for country, stored in (("PH", "639171234567"), ("US", "12175550142"), ("GB", "441174960123"),
                            ("AU", "61412345678")):
        assert normalize_local_phone(stored, country) == stored


def test_a_number_without_a_country_is_looked_up_under_each():
    assert phone_readings("0917 123 4567")[0] == "639171234567"  # home first
    assert "447911123456" in phone_readings("07911 123456") and "12175550142" in phone_readings("(217) 555-0142")
    assert phone_readings("+1 217 555 0142") == ["12175550142"] and phone_readings("") == []


def test_numbers_saved_as_philippine_by_mistake_are_recognised():
    assert misread_as_home("632175550142", "US") == "12175550142"
    assert misread_as_home("631174960123", "GB") == "441174960123"
    assert misread_as_home("639171234567", "US") is None  # a real Philippine mobile, or New York: nobody can tell
    assert misread_as_home("12175550142", "US") is None and misread_as_home("632175550142", "PH") is None


def test_the_example_is_one_from_their_country():
    assert example_mobile("PH") == "0917 123 4567" and example_mobile("GB").startswith("07")
    assert example_mobile("US").startswith("(")
