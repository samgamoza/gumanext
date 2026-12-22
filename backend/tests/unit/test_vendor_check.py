"""Judging a data vendor's sample: reading whatever file they send, finding the same business, and a fair score."""

import duckdb
import pytest

from app.domains.business_discovery.providers.overture import DuckDbPlacesReader
from app.domains.business_discovery.vendor_check import (
    MAX_ROWS,
    SampleError,
    SampleRow,
    find_place,
    judge,
    likely_range,
    read_sample,
    site,
    summarize,
    tokens,
    unchecked,
)

PLACE = {"name": "Bäckerei Müller", "phone": "+49301234567", "email": "info@mueller.de",
         "website": "https://www.mueller.de/start", "address": {"postcode": "10115"}}


def row(name="Bäckerei Müller GmbH", **kw) -> SampleRow:
    return SampleRow(line=2, name=name, place="Berlin", **kw)


# --- Reading ------------------------------------------------------------------------------------------------
def test_a_file_is_read_whatever_its_separator_encoding_and_headings():
    text = "Firma;Ort;PLZ;Telefon;E-Mail\nBäckerei Müller;Köln;50667;0221 / 123 456 7;Info@Mueller.de\n;Köln;;;\n"
    for data in (text.encode("cp1252"), text.encode("utf-8-sig"), text.encode("utf-16")):
        sample = read_sample(data, "DE")
        assert [(r.name, r.place, r.postcode, r.phone, r.email) for r in sample.rows] == [
            ("Bäckerei Müller", "Köln", "50667", "492211234567", "info@mueller.de")]
        assert sample.skipped == 1 and sample.columns["name"] == "Firma"


def test_a_state_joins_the_city_and_a_mobile_stands_in_for_a_missing_phone():
    r = read_sample(b"Company Name,City,State,Phone,Mobile\nJoe's,Springfield,IL,,(217) 314-9435\n", "US").rows[0]
    assert (r.place, r.phone) == ("Springfield, Illinois", "12173149435")


@pytest.mark.parametrize(("cells", "problem"), [
    ("03 52** ****,", "phone masked"), ("0000000000,", "phone invalid"), ("12,", "phone invalid"),
    (",i***@shop.com", "email masked"), (",not-an-email", "email invalid"),
])
def test_unusable_contacts_are_named_not_counted(cells, problem):
    r = read_sample(f"Name,City,Phone,Email\nShop,Geelong,{cells}\n".encode(), "AU").rows[0]
    assert r.phone is None and r.email is None and r.problems == (problem,)


def test_duplicates_and_long_files_are_trimmed():
    twice = read_sample(b"Name,City\nShop Ltd,Leeds\nSHOP,Leeds\n", "GB")
    assert len(twice.rows) == 1 and twice.duplicates == 1
    long = read_sample(("Name,City\n" + "".join(f"Shop {n},Leeds\n" for n in range(MAX_ROWS + 5))).encode(), "GB")
    assert len(long.rows) == MAX_ROWS and long.truncated


@pytest.mark.parametrize(("data", "says"), [
    (b"PK\x03\x04rest", "Excel"), (b"", "no businesses"), (b"Name,City\n", "no businesses"),
    (b"Phone,Email\n1,2\n", "the business name and the city"), (b"Name,City\n,Leeds\n", "business name"),
])
def test_a_file_that_can_not_be_judged_says_why(data, says):
    with pytest.raises(SampleError, match=says):
        read_sample(data, "GB")


# --- Finding ------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("listing", [
    row(),  # the same name, legal form aside
    row("Müller Backwaren", phone="49301234567"), row("Müller Backwaren", website="mueller.de"),
])
def test_the_same_business_is_found(listing):
    assert find_place(listing, [{"name": "Other"}, PLACE], "DE") is PLACE


@pytest.mark.parametrize("listing", [
    row("Müller Backwaren"), row("Friseur Schmidt", phone="49301234567"),
    row("Müller Backwaren", website="facebook.com/mueller"),
])
def test_a_likeness_is_not_a_match(listing):
    assert find_place(listing, [{**PLACE, "website": "https://facebook.com/x"}, PLACE], "DE") is None


def test_the_strongest_proof_wins():
    branch = {**PLACE, "phone": "+49309999999"}
    assert find_place(row(phone="49301234567"), [branch, PLACE], "DE") is PLACE


def test_names_and_sites():
    assert tokens("Bäckerei Müller GmbH & Co. KG") == tokens("BACKEREI MULLER") and tokens("Ltd") == ("ltd",)
    assert site("HTTPS://www.Shop.co.uk/a") == "shop.co.uk" and site("not a site") is None is site("facebook.com/x")


# --- Judging ------------------------------------------------------------------------------------------------
@pytest.mark.parametrize(("vendor", "place", "phone", "adds"), [
    ({"phone": "49301234567"}, PLACE, "same", False), ({"phone": "49300000001"}, PLACE, "different", False),
    ({}, PLACE, "overture_only", False), ({"phone": "49301234567"}, {**PLACE, "phone": None}, "vendor_only", True),
    ({"phone": "49301234567"}, None, "vendor_only", True), ({}, None, "neither", False),
])
def test_only_what_overture_lacks_counts_as_added(vendor, place, phone, adds):
    result = judge(row(**vendor), place, "DE")
    assert (result["phone"], result["adds"]) == (phone, adds)


def test_hidden_details_are_left_out_unless_the_rest_already_adds_something():
    masked = ("email masked",)
    assert judge(row(problems=masked), None, "DE")["status"] == "unchecked"
    assert judge(row(phone="49301234567", problems=masked), None, "DE")["adds"]


def _results(adds: int, total: int) -> list[dict]:
    return [judge(row(phone="49301234567"), None if n < adds else PLACE, "DE") for n in range(total)]


@pytest.mark.parametrize(("adds", "total", "verdict"), [
    (10, 10, "too_small"), (70, 100, "worth_it"), (40, 100, "mixed"), (10, 100, "little"),
])
def test_verdicts(adds, total, verdict):
    s = summarize(_results(adds, total))
    assert s["verdict"] == verdict and s["score"] == round(adds / total * 100)
    assert s["score_low"] <= s["score"] <= s["score_high"]


def test_the_price_is_per_contact_you_do_not_have():
    assert summarize(_results(25, 100), 0.40)["cost_per_added"] == 1.60
    assert summarize(_results(0, 40), 0.40)["cost_per_added"] is None


def test_unchecked_rows_do_not_move_the_score():
    s = summarize([*_results(5, 10), unchecked(row(), "no such city")])
    assert (s["checked"], s["unchecked"], s["score"]) == (10, 1, 50)
    assert summarize([unchecked(row(), "x")])["checked"] == 0


def test_a_small_sample_has_a_wide_range():
    assert [round(x, 2) for x in likely_range(3, 10)] == [0.11, 0.60] and likely_range(0, 0) == (0.0, 1.0)


def test_lookalikes_come_from_the_real_query():
    reader = DuckDbPlacesReader()
    reader._con = duckdb.connect()
    reader._con.execute("""CREATE TEMP TABLE city AS SELECT * FROM (VALUES
        ('Bøckmann''s Frisør', '+47 55 25 85 85', NULL, NULL),
        ('Elsewhere', '+4711111111', 'https://www.shop.no/a', 'a@b.no'),
        ('Unrelated', NULL, NULL, NULL)) t(name, phone, website, email)""")
    reader._con.execute("ALTER TABLE city ADD COLUMN hierarchy VARCHAR[]")
    reader._con.execute("ALTER TABLE city ADD COLUMN socials VARCHAR[]")

    def found(*args):
        return [p["name"] for p in reader.lookalikes(*args)]

    assert found(["4755258585"], [], []) == ["Bøckmann's Frisør"] == found([], [], ["bockmanns"])
    assert found([], ["shop.no"], []) == ["Elsewhere"] and found([], [], []) == []
    assert reader.coverage() == {"places": 3, "phones": 2, "emails": 1}
