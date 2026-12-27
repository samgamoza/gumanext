"""How a stored phone number is written for people to read.

Numbers are stored as digits with the country calling code (639171234567, 12175550142), and `tel:` links always use
that international form. Only the text people see is formatted here, by Google's rules for each country.
"""

from __future__ import annotations

import re

import phonenumbers
from phonenumbers import Leniency, PhoneNumberFormat, PhoneNumberMatcher, PhoneNumberType

from app.domains.geo.countries import country_or_home, is_home

# People in the Philippines write mobile numbers in more ways than the general rules expect.
_HOME_PHONE = re.compile(r"(?:\+?63|0)9\d{2}[\s-]?\d{3}[\s-]?\d{4}\b|\+\d{8,15}\b")
_EXTENSION = re.compile(r"\s*(?:,|;|#|x|ext\w*\.?).*$", re.I)


def find_phone(text: str, *countries: str | None) -> str | None:
    """The first phone number in what someone wrote, as they wrote it: a local number of one of these countries (the
    home country when none is given), or an international one. A price, a date or half a number is not one."""
    for country in countries or (None,):
        if is_home(country):
            if found := _HOME_PHONE.search(text):
                return found.group(0)
            continue
        where = country_or_home(country)
        for match in PhoneNumberMatcher(text, where.code):
            return _EXTENSION.sub("", match.raw_string)
        # Written like a full local number ("07700 900123") but not one in use: a slip of the finger, or a new range.
        for match in PhoneNumberMatcher(text, where.code, leniency=Leniency.POSSIBLE):
            if where.trunk_prefix == "0" and re.match(r"\(?0", match.raw_string) \
                    and len(re.sub(r"\D", "", match.raw_string)) >= 10:
                return _EXTENSION.sub("", match.raw_string)
    international = next(iter(PhoneNumberMatcher(text, None)), None)  # "+1 217 555 0142", with its spaces
    return _EXTENSION.sub("", international.raw_string) if international else None


def misread_as_home(value: str | None, country: str | None) -> str | None:
    """The number a business abroad was really given, when it was saved as a Philippine one: a visitor in the US typed
    (217) 555-0142 and 632175550142 was stored. None when the saved number is fine or could be right as it is."""
    home = country_or_home(None).calling_code
    if is_home(country) or not value or not value.isdigit() or not value.startswith(home):
        return None
    if phonenumbers.is_valid_number(phonenumbers.parse(f"+{value}")):
        return None
    where = country_or_home(country)
    really = where.calling_code + value[len(home):]
    return really if phonenumbers.is_valid_number(phonenumbers.parse(f"+{really}")) else None


def example_mobile(country: str | None) -> str:
    """What a mobile number looks like there, to show people how to type theirs."""
    if is_home(country):
        return "0917 123 4567"
    number = phonenumbers.example_number_for_type(country_or_home(country).code, PhoneNumberType.MOBILE)
    return phonenumbers.format_number(number, PhoneNumberFormat.NATIONAL)


def display_phone(value: str | None, country: str | None = None) -> str | None:
    """639171234567 -> 0917 123 4567, 12175550142 -> (217) 555-0142, 441174960123 -> 0117 496 0123.

    The way people inside the number's country write it. With the business's `country` given, a number from another
    one keeps its calling code (+44 117 496 0123), as does a number that isn't valid. Anything that isn't stored
    digits is returned as it is."""
    if not value or not str(value).isdigit():
        return value
    try:
        number = phonenumbers.parse(f"+{value}")
    except phonenumbers.NumberParseException:
        return f"+{value}"
    abroad = country is not None and str(number.country_code) != country_or_home(country).calling_code
    local = phonenumbers.is_valid_number(number) and not abroad
    return phonenumbers.format_number(number, PhoneNumberFormat.NATIONAL if local else PhoneNumberFormat.INTERNATIONAL)
