"""The builder's own wording, phone numbers and photo instructions suit the business's country."""

import re

import pytest

from app.agents.content_agent import system_prompt
from app.domains.booking.presets import preset_for
from app.domains.business_discovery.normalization import normalize_local_phone
from app.domains.business_profile.industry_catalog import CATALOG, COMMON_FAQ, get_industry, local_wording
from app.domains.business_profile.profiler import ProfileInput, build_profile
from app.domains.chatbot.knowledge import entries_from_content
from app.domains.geo.phones import display_phone
from app.domains.presence.google_business import _PHONE, google_business_pack
from app.domains.presence.seo_profile import seo_profile
from app.domains.taxonomy.seed import load_seed
from app.domains.website_factory.content import ContentContext, TemplateContentGenerator
from app.domains.website_factory.content_quality import fabricated_claims
from app.domains.website_factory.images import PHOTO_SCENES, image_prompt
from tests.unit.test_phase5_presence import _facts

# Words from the Philippines that owners in the US or the UK wouldn't use or recognise.
HOME_ONLY = re.compile(r"vulcaniz|aircon|\bHMO\b|annulment|government contributions|notarial|barong|bilao|tarpaulin|"
                       r"pasalubong|philippin|filipin|day tours", re.I)


@pytest.mark.parametrize(("stored", "country", "shown"), [
    ("639171234567", "PH", "0917 123 4567"),
    ("63281234567", "PH", "(02) 8123 4567"),
    ("12175550142", "US", "(217) 555-0142"),
    ("19025550118", "CA", "(902) 555-0118"),
    ("441174960123", "GB", "0117 496 0123"),
    ("442079460123", "GB", "020 7946 0123"),
    ("447700900123", "GB", "+44 7700 900123"),  # a number that isn't in use: international, still readable
    ("61355501234", "AU", "(03) 5550 1234"),
    ("4722123456", "NO", "22 12 34 56"),
    ("441174960123", "US", "+44 117 496 0123"),  # a number from abroad keeps its calling code
    ("19025550118", "US", "(902) 555-0118"),  # Canada and the US share theirs
    ("639171234567", None, "0917 123 4567"),  # a site built before its country was recorded: the number's own rules
    ("12175550142", None, "(217) 555-0142"),
    ("(217) 555-0142 ext. 3", "US", "(217) 555-0142 ext. 3"),  # not stored digits: as the owner wrote it
    ("0", "US", "+0"),
    ("", "US", ""), (None, "US", None),
])
def test_phone_numbers_are_written_the_way_their_country_does(stored, country, shown):
    assert display_phone(stored, country) == shown


@pytest.mark.parametrize(("typed", "country", "stored"), [
    ("0917 123 4567", None, "639171234567"),
    ("0917 123 4567", "PH", "639171234567"),
    ("(217) 555-0142", "US", "12175550142"),
    ("0117 496 0123", "GB", "441174960123"),
    ("+44 117 496 0123", "US", "441174960123"),
])
def test_a_number_typed_the_local_way_is_stored_in_full_and_reads_back(typed, country, stored):
    assert normalize_local_phone(typed, country) == stored


def test_a_philippine_business_keeps_its_wording():
    for key, spec in CATALOG.items():
        assert get_industry(key) is spec and get_industry(key, "PH") is spec
    services = dict(get_industry("auto_repair", "PH").services)
    assert services["Tire Services"] == "Tire changes, vulcanizing and alignment." and "Aircon Service" in services


def test_car_repair_services_in_the_us_and_the_uk():
    assert get_industry("auto_repair", "US").services[2:] == (
        ("Tire Services", "Tire changes, puncture repairs and wheel alignment."),
        ("Air Conditioning Service", "Checking and repairing car air conditioning."))
    assert get_industry("auto_repair", "GB").services[2:] == (
        ("Tyre Services", "Tyre changes, puncture repairs and wheel alignment."),
        ("Air Conditioning Service", "Checking and repairing car air conditioning."))


@pytest.mark.parametrize("country", ["US", "CA", "GB", "AU"])
def test_nothing_the_builder_puts_on_a_site_abroad_is_philippine_wording(country):
    said = [system_prompt(country)]
    for key in CATALOG:
        spec = get_industry(key, country)
        said += [text for pair in (*spec.services, *spec.faq) for text in pair]
        said += [spec.label, spec.noun, spec.headline]
    for node in load_seed().nodes:  # a category's services reach a site by name
        said += [local_wording(name, country) for name, _ in node.services]
    assert [text for text in said if HOME_ONLY.search(text)] == []


def test_every_replaced_phrase_is_still_one_we_use():
    """The list goes by exact phrase: editing the catalog or the taxonomy must not leave it behind."""
    from app.domains.business_profile.industry_catalog import _BRITISH, _NAMES_ABROAD, _TEXT_ABROAD

    assert set(_NAMES_ABROAD) | set(_TEXT_ABROAD) | set(_BRITISH) <= _standard_phrases()


def _standard_phrases() -> set[str]:
    """Everything of ours that can reach a site: catalog copy, category names, services and pages, booking starters."""
    ours = {text for spec in CATALOG.values() for pair in (*spec.services, *spec.faq) for text in pair}
    ours |= {text for spec in CATALOG.values() for text in (spec.label, spec.noun, spec.headline)}
    for node in load_seed().nodes:
        ours |= {node.name, *(name for name, _ in node.services), *(title for _, title in node.pages)}
        ours |= {s["name"] for s in (preset_for(node.key) or {}).get("services", ())}
    return ours


# Spellings and words the UK doesn't use.
AMERICAN = re.compile(r"\b(tires?|colors?|centers?|enroll\w*|inquir\w*|programs?|takeout|remodeling|jewelry|"
                      r"aluminum|catalog|neighbor\w*|favorites?|gray|flavors?|cozy|travelers?|drugstore|canceled|"
                      r"licensed?|(?!siz|re?siz)\w+[iy]z(e|ed|es|ing|ation))\b", re.I)


@pytest.mark.parametrize("country", ["GB", "IE", "AU", "NZ"])
def test_british_spelling_in_everything_the_builder_writes(country):
    american = {text for text in _standard_phrases() if AMERICAN.search(text)}
    assert {"Takeout", "Enrollment FAQ", "Hair color", "Tire Services"} <= american
    assert [t for t in american if AMERICAN.search(local_wording(t, country))] == []
    assert not any(AMERICAN.search(text) for pair in COMMON_FAQ for text in pair)  # used as they are everywhere
    assert local_wording("Takeout", country) == "Takeaway" and local_wording("Programs", country) == "Programmes"


@pytest.mark.parametrize("country", ["PH", "US", "CA", None])
def test_american_spelling_stays_where_it_is_used(country):
    for text in ("Takeout", "Enrollment FAQ", "Hair color", "Renovation & Remodeling"):
        assert local_wording(text, country) == text


def test_what_an_owner_wrote_keeps_its_spelling():
    for text in ("Color Studio Sessions", "Fitness Center Tours", "Takeout Fridays"):
        assert local_wording(text, "GB") == text


@pytest.mark.parametrize(("country", "name", "description"), [
    ("PH", "Aircon Service", "Cleaning and repairing car aircon."),
    ("US", "Air Conditioning Service", "Checking and repairing car air conditioning."),
    ("GB", "Air Conditioning Service", "Checking and repairing car air conditioning."),
])
def test_a_profile_and_its_copy_agree_on_the_services(country, name, description):
    profile = build_profile(ProfileInput("Otterbrook Auto Repair", "Springfield", None, "auto repair", country=country))
    assert profile.services[3] == name

    def items(services):
        ctx = ContentContext("Otterbrook Auto Repair", "auto_repair", "Springfield", None, None, None, None, None,
                             services, None, None, country)
        return {i["name"]: i["description"] for i in
                TemplateContentGenerator().blocks(ctx, {"services"})["services"]["items"]}

    assert items(profile.services)[name] == description
    assert items(["Aircon Service"]) == {"Aircon Service": description}  # a profile from before keeps its names
    assert items(["Key Cutting"]) == {"Key Cutting": "Ask us about key cutting."}


def test_photo_instructions_name_the_place_only_when_it_is_known():
    assert ", in Springfield, Illinois. " in image_prompt("auto_repair", "hero", place="Springfield, Illinois")
    assert ", in Bristol. " in image_prompt("dental", "hero", place="Bristol")
    assert ", in Angeles City, Philippines. " in image_prompt("dental", "hero", place="Angeles City, Philippines")
    for industry in (*PHOTO_SCENES, "general"):  # the shared library is for businesses anywhere
        prompt = image_prompt(industry, "hero")
        assert "Philippine" not in prompt and ". Quiet moment" in prompt


@pytest.mark.parametrize(("country", "phone", "shown", "ending", "categories"), [
    ("PH", "639171234567", "0917 123 4567", "Philippines", ("Restaurant", ["Filipino restaurant"])),
    ("US", "12175550142", "(217) 555-0142", "United States", ("Restaurant", [])),
    ("GB", "441174960123", "0117 496 0123", "United Kingdom", ("Restaurant", [])),
])
def test_the_listing_kit_suits_the_country(country, phone, shown, ending, categories):
    facts = _facts(country=country, phone=phone, industry="restaurant")
    nap = seo_profile(facts, site_contact={}, audit=None, normalize_phone=lambda p: p)
    assert nap["nap"]["phone_local"] == shown and nap["nap"]["phone_international"] == f"+{phone}"
    assert nap["nap"]["address"].endswith(ending)
    why = next(c["why"] for c in nap["citations"] if c["key"] == "facebook")
    assert ("Filipino" in why) == (country == "PH")
    pack = google_business_pack(facts)
    assert (pack["primary_category"], pack["additional_categories"]) == categories
    assert _PHONE.sub("", f"Call {shown} today") == "Call  today"  # Google doesn't allow numbers in descriptions


def test_the_website_assistant_gives_the_number_as_people_write_it():
    def contact(**business):
        return next(e["content"] for e in entries_from_content("X", {}, business) if e["section"] == "contact")

    assert "phone (217) 555-0142" in contact(phone="12175550142", country="US")
    assert "phone 0117 496 0123" in contact(phone="441174960123", country="GB")
    assert "phone 0917 123 4567" in contact(phone="639171234567", country="PH")


def test_invented_prices_are_caught_in_every_currency():
    for price in ("₱500", "$25", "£25", "€25"):
        assert fabricated_claims(f"A check-up is {price}.") == ["prices"]
