"""What each site-factory industry means for a website: its copy, services, audience, tone, value and schema type.

Which industry a business is in is decided by the business taxonomy (app/domains/taxonomy): every category there
points at one of these. The words sellers use live only in the taxonomy.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from functools import cache

from app.domains.geo.countries import american_spelling, country_or_home, is_home


@dataclass(frozen=True)
class IndustrySpec:
    key: str
    label: str
    category: str  # template master category (06-template-factory)
    noun: str  # with its article, to finish "Santos is ... in Angeles City"
    headline: str  # the homepage's first line, before "in <city>"; empty: use the business's name
    services: tuple[tuple[str, str], ...]  # (name, description)
    target_audience: str
    brand_tone: str
    value: int  # 0-100 commercial value used by opportunity scoring
    schema_type: str  # schema.org LocalBusiness subtype
    faq: tuple[tuple[str, str], ...] = field(default_factory=tuple)


CATALOG: dict[str, IndustrySpec] = {
    spec.key: spec
    for spec in [
        IndustrySpec(
            "construction", "Construction", "construction",
            "a construction company", "Building and renovation",
            (("General Construction", "New houses, shops and other buildings."),
             ("Renovation & Remodeling", "Kitchens, bathrooms and whole interiors."),
             ("Roofing", "New roofs, roof repairs and waterproofing."),
             ("Carpentry", "Cabinets, custom woodwork and framing."),
             ("Project Management", "Planning, permits, schedules and site supervision.")),
            "residential and commercial property owners", "professional", 85, "HomeAndConstructionBusiness",
            (("Do you handle building permits?", "Tell us about the project first, and ask us which permits it needs."),
             ("What should I send you for an estimate?", "The location, the size of the job, and a few photos if you have them."),),
        ),
        IndustrySpec(
            "plumbing", "Plumbing", "construction",
            "a plumbing business", "Plumbing repairs and installation",
            (("Leak Repairs", "Finding and fixing leaks in pipes, taps and toilets."),
             ("Pipe Installation", "New water lines, and old pipes replaced."),
             ("Drain Cleaning", "Unblocking sinks, toilets and main drains."),
             ("Water Heater Service", "Installing and servicing water heaters.")),
            "homes and businesses", "dependable", 75, "Plumber",
            (("Do you handle emergency repairs?", "Tell us what's wrong and ask how soon we can come."),),
        ),
        IndustrySpec(
            "electrical", "Electrical Services", "construction",
            "an electrical business", "Wiring and electrical repairs",
            (("Electrical Wiring", "New wiring and rewiring for homes and offices."),
             ("Troubleshooting", "Finding and fixing electrical faults."),
             ("Lighting Installation", "Indoor and outdoor lights."),
             ("Maintenance", "Regular checks of your electrical system.")),
            "homes and businesses", "dependable", 75, "Electrician",
        ),
        IndustrySpec(
            "restaurant", "Restaurant", "restaurant",
            "a restaurant", "Come and eat with us",
            (("Dine-In", "Sit down and eat with us."),
             ("Takeout", "Order ahead and pick it up."),
             ("Catering", "Food for parties, offices and events."),
             ("Private Events", "Reserve the place for a birthday or a get-together.")),
            "local diners and families", "warm", 60, "Restaurant",
            (("Do you accept reservations?", "Ask us first. Tell us the date, the time and how many of you are coming."),
             ("Do you offer catering?", "Tell us the date, the number of guests and the food you have in mind, and we'll let you know."),),
        ),
        IndustrySpec(
            "medical_clinic", "Medical Clinic", "medical",
            "a medical clinic", "Medical care",
            (("General Consultation", "See a doctor for a check-up or about a concern."),
             ("Laboratory Services", "Routine lab tests and screenings."),
             ("Preventive Care", "Vaccinations and yearly physical exams."),
             ("Medical Certificates", "Medical certificates for work or school.")),
            "patients and families", "caring", 90, "MedicalClinic",
            (("Do I need an appointment?", "It's best to ask before you come. We'll tell you the schedule for that day."),
             ("Do you accept HMO?", "Tell us which HMO you have and we'll check."),),
        ),
        IndustrySpec(
            "dental", "Dental Clinic", "medical",
            "a dental clinic", "Your dentist",
            (("Dental Check-ups", "Regular check-ups and cleaning."),
             ("Tooth Extraction", "Having a tooth taken out."),
             ("Orthodontics", "Braces and other ways to straighten teeth."),
             ("Cosmetic Dentistry", "Whitening, veneers and other work on how your teeth look.")),
            "patients and families", "caring", 90, "Dentist",
            (("How often should I visit the dentist?", "Every six months is common, but ask your dentist what's right for you."),),
        ),
        IndustrySpec(
            "legal", "Law Firm", "legal",
            "a law firm", "Legal help",
            (("Legal Consultation", "Talk through your situation and your options."),
             ("Corporate Law", "Business registration, contracts and compliance."),
             ("Family Law", "Annulment, custody and estate matters."),
             ("Notarial Services", "Notarizing documents and affidavits.")),
            "individuals and businesses", "authoritative", 95, "LegalService",
            (("How do I schedule a consultation?", "Send us a short note about your concern and the days you're free."),),
        ),
        IndustrySpec(
            "accounting", "Accounting Firm", "legal",
            "an accounting firm", "Bookkeeping and tax help",
            (("Bookkeeping", "Keeping your books up to date."),
             ("Tax Compliance", "Preparing and filing your tax returns."),
             ("Business Registration", "Help with registering your business."),
             ("Payroll Services", "Payroll and the government contributions that go with it.")),
            "small and medium businesses", "professional", 85, "AccountingService",
        ),
        IndustrySpec(
            "education", "School", "education",
            "a school", "Learn with us",
            (("Academic Programs", "Our regular classes and subjects."),
             ("Tutoring", "Extra help with lessons and homework."),
             ("Enrichment Classes", "Classes outside the regular lessons."),
             ("Enrollment Assistance", "Help with requirements and enrollment.")),
            "students and parents", "encouraging", 70, "EducationalOrganization",
            (("When is enrollment?", "Ask us for this year's dates and requirements."),),
        ),
        IndustrySpec(
            "beauty", "Beauty & Wellness", "beauty",
            "a beauty and wellness shop", "Look after yourself",
            (("Hair Services", "Cuts, color and styling."),
             ("Nail Care", "Manicures and pedicures."),
             ("Skin Care", "Facials and skin treatments."),
             ("Massage", "Massage and other body treatments.")),
            "local clients", "friendly", 65, "BeautySalon",
            (("Do you accept walk-ins?", "Message us before you come and we'll tell you if there's a free slot."),),
        ),
        IndustrySpec(
            "resort", "Resort & Hospitality", "resort",
            "a resort", "Stay with us",
            (("Accommodation", "Rooms for couples, families and groups."),
             ("Day Tours", "Come for the day, without staying the night."),
             ("Events & Functions", "A place for weddings, parties and company outings."),
             ("Amenities", "Ask us what's open during your stay.")),
            "travelers and families", "inviting", 90, "Resort",
            (("How do I book?", "Send us your dates and how many of you are coming, and we'll check if there's room."),),
        ),
        IndustrySpec(
            "retail", "Retail Store", "retail",
            "a store", "Shop with us",
            (("In-Store Shopping", "Come in and look around."),
             ("Bulk Orders", "Prices for businesses and resellers who buy in volume."),
             ("Delivery", "Ask us if we deliver to your area."),
             ("Special Orders", "Ask us for items we don't have in stock.")),
            "local shoppers", "friendly", 60, "Store",
        ),
        IndustrySpec(
            "auto_repair", "Auto Repair", "general",
            "an auto repair shop", "Car repair and servicing",
            (("Preventive Maintenance", "Oil changes and regular servicing."),
             ("Engine Repair", "Finding and fixing engine problems."),
             ("Tire Services", "Tire changes, vulcanizing and alignment."),
             ("Aircon Service", "Cleaning and repairing car aircon.")),
            "vehicle owners", "dependable", 70, "AutoRepair",
        ),
        IndustrySpec(
            "general", "Local Business", "general",
            "a local business", "",
            (("Products & Services", "Ask us what we have and how much it is."),
             ("Customer Support", "Ask us anything, before or after you buy."),
             ("Consultation", "Tell us what you need.")),
            "local customers", "friendly", 50, "LocalBusiness",
        ),
    ]
}

GENERAL = CATALOG["general"]

# Common FAQ entries applied to every industry (target: 10-20 entries per site). The website's chat assistant answers
# from these too, so an answer may only say what we know: ask, rather than claim hours, payments or walk-ins.
COMMON_FAQ: tuple[tuple[str, str], ...] = (
    ("Where are you located?", "We're in {city}{province_suffix}. Ask us if you need directions."),
    ("How can I contact {name}?", "Use the contact details on this website, or send us a message with the form."),
    ("What services do you offer?", "We offer {service_list}. If you don't see what you need, ask us."),
    ("What are your business hours?", "Ask us before you come and we'll tell you the hours for that day."),
    ("How do I ask for a price?", "Tell us what you need in the contact form and we'll get back to you."),
    ("Which areas do you serve?", "We're based in {city}. Tell us where you are and we'll let you know."),
    ("How can I pay?", "Ask us which ways of paying we accept before you order or visit."),
    ("How soon will you reply?", "As soon as we can, during business hours."),
)


# The catalog and the taxonomy are written for the home country. These are the words of theirs that people elsewhere
# don't use, and what a business abroad says instead: names of services (and of the odd category) ...
_NAMES_ABROAD: dict[str, str] = {
    "Aircon Service": "Air Conditioning Service",
    "Aircon Cleaning": "Air Conditioning Cleaning",
    "Aircon Repair": "Air Conditioning Repair",
    "Day Tours": "Day Visits",
    "Gowns and Barong": "Gowns and Suits",
    "Notarial Services": "Notary Services",
    "Pasalubong Packs": "Gift Packs",
    "Tarpaulins and Signs": "Banners and Signs",
    "Tire and Vulcanizing": "Tire Shop",
}
# ... what the catalog says about a service, and the odd question.
_TEXT_ABROAD: dict[str, str] = {
    "Tire changes, vulcanizing and alignment.": "Tire changes, puncture repairs and wheel alignment.",
    "Cleaning and repairing car aircon.": "Checking and repairing car air conditioning.",
    "Annulment, custody and estate matters.": "Divorce, custody and estate matters.",
    "Payroll and the government contributions that go with it.": "Payroll and the taxes that go with it.",
    "Do you accept HMO?": "Do you accept health insurance?",
    "Tell us which HMO you have and we'll check.": "Tell us which insurance you have and we'll check.",
}


# American spellings and words among our standard phrases (services, pages, booking starters), as the countries that
# write "colour" have them. Whole phrases again, so an owner's own "Color Studio" is left alone.
_BRITISH: dict[str, str] = {
    "Academic Programs": "Academic Programmes",
    "Cuts, color and styling.": "Cuts, colour and styling.",
    "Enroll or inquire": "Enrol or enquire",
    "Enrollment Assistance": "Enrolment Assistance",
    "Enrollment FAQ": "Enrolment FAQ",
    "Hair color": "Hair colour",
    "Help with requirements and enrollment.": "Help with requirements and enrolment.",
    "Inquire": "Enquire",
    "Notarizing documents and affidavits.": "Notarising documents and affidavits.",
    "Programs": "Programmes",
    "Renovation & Remodeling": "Renovation & Remodelling",
    "Takeout": "Takeaway",
    "Tutoring and Review Center": "Tutoring and Review Centre",
    "When is enrollment?": "When is enrolment?",
}


def local_wording(text: str, country: str | None) -> str:
    """Our own standard wording as a business in `country` would put it. Only whole phrases we wrote are changed, so
    a name an owner or staff typed stays as it is, apart from "tire" where the country writes "tyre"."""
    if is_home(country):
        return text
    text = _NAMES_ABROAD.get(text) or _TEXT_ABROAD.get(text) or text
    return text if american_spelling(country) else re.sub(r"\b([Tt])ire(s?)\b", r"\1yre\2", _BRITISH.get(text, text))


@cache
def _spec_abroad(key: str, country: str) -> IndustrySpec:
    def local(pairs: tuple[tuple[str, str], ...]) -> tuple[tuple[str, str], ...]:
        return tuple((local_wording(a, country), local_wording(b, country)) for a, b in pairs)

    spec = CATALOG[key]
    return replace(spec, services=local(spec.services), faq=local(spec.faq))


def get_industry(key: str | None, country: str | None = None) -> IndustrySpec:
    """The industry, worded for a business in `country` (the home country when not given)."""
    spec = CATALOG.get(key or "", GENERAL)
    return spec if is_home(country) else _spec_abroad(spec.key, country_or_home(country).code)


def classify(name: str, hint: str | None = None, description: str | None = None) -> tuple[IndustrySpec, float]:
    """Return (industry, confidence) from a listing's name and category label.

    The words live in the business taxonomy (app/domains/taxonomy/taxonomy_seed.json), not here: this is the
    taxonomy's name-only guess, reduced to the industry the site factory needs. Code with a database at hand uses
    `TaxonomyService.index()` instead, which includes staff edits."""
    from app.domains.taxonomy.seed import seed_index

    _, industry, confidence = seed_index().classify_name(name, hint, description)
    return get_industry(industry), confidence
