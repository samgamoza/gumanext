"""When a map listing and a register entry are certainly one business. The cases are real Bergen look-alikes."""

import pytest

from app.domains.business_discovery.register_match import Listing, Match, RegisterEntry, best_match, name_tokens


def entry(id_, name, **kw) -> RegisterEntry:
    return RegisterEntry(id_, name, **kw)


@pytest.mark.parametrize(("listing", "entries", "expected"), [
    # The same phone, written differently, and a shared distinctive name.
    (Listing("Peter Nygård", "+4797782558"), [entry("1", "TANNLEGE PETER NYGÅRD", phones=("97 78 25 58",))],
     Match("1", "phone")),
    (Listing("Fixbil Nesttun", website="https://www.fixbil.no/nesttun"),
     [entry("1", "FIXBIL NESTTUN AS", website="fixbil.no")], Match("1", "website")),
    (Listing("Sr Regnskap", postcode="5035"), [entry("1", "SR REGNSKAP AS", postcode="5035"),
                                               entry("2", "SR DAHL", postcode="5035")], Match("1", "postcode")),
    # A place a company trades from stands for the company; both entries agree, so it isn't ambiguous.
    (Listing("Bergen Biff", postcode="5003"), [entry("1", "BERGEN BIFF AS", postcode="5003"),
                                               entry("9", "BERGEN BIFF AS", parent_id="1", postcode="5003")],
     Match("1", "postcode")),
])
def test_certain_matches(listing, entries, expected):
    assert best_match(listing, entries) == expected


@pytest.mark.parametrize(("why", "listing", "entries"), [
    ("a name alone", Listing("Konow", "+4791370787", postcode="5236"), [entry("1", "KONOW AS", postcode="3150")]),
    ("a postcode alone", Listing("Sushi Roll", postcode="5003"), [entry("1", "BERGEN BIFF AS", postcode="5003")]),
    ("a phone and only trade words in common", Listing("Salong Hår", "+4755000000"),
     [entry("1", "HÅR INVEST AS", phones=("55000000",))]),
    ("two organisations fit", Listing("Lian", postcode="5003"),
     [entry("1", "LIAN AS", postcode="5003"), entry("2", "LIAN", postcode="5003")]),
    ("one phone, but another organisation has the exact name", Listing("Dyrkolbotn Vvs", "+4792920643"),
     [entry("1", "DYRKOLBOTN SERVICE", phones=("92920643",)), entry("2", "DYRKOLBOTN VVS AS")]),
    ("a website many share", Listing("Natland", website="https://facebook.com/a"),
     [entry("1", "NATLAND AS", website="www.facebook.com/b")]),
    ("nothing to compare", Listing("✂"), [entry("1", "✂")]),
    ("no candidates", Listing("Natland", "+4755902039"), []),
])
def test_anything_less_is_refused(why, listing, entries):
    assert best_match(listing, entries) is None, why


def test_names_are_compared_without_spelling_and_legal_form():
    assert name_tokens("10na's Frisør AS") == name_tokens("10NA`S FRISØR") == ("10nas", "frisor")
    assert name_tokens("Cut & Color") == name_tokens("CUT OG COLOR")
    assert name_tokens("AS") == ("as",)  # never stripped to nothing
