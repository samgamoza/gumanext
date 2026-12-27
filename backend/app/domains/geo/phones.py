"""How a stored phone number is written for people to read.

Numbers are stored as digits with the country calling code (639171234567, 12175550142), and `tel:` links always use
that international form. Only the text people see is formatted here, by Google's rules for each country.
"""

from __future__ import annotations

import phonenumbers
from phonenumbers import PhoneNumberFormat

from app.domains.geo.countries import country_or_home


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
