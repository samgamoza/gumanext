"""Our business types in Overture Maps' own category names (its `taxonomy.hierarchy`, release 2026-12).

A place matches when any name listed here is in its hierarchy, so "restaurant" also finds an Italian one. The
names were read from Overture's data, not guessed; `tests/unit/test_overture.py` checks every one of our types
is here. A type Overture has no name for maps to nothing, and the sweep says so instead of returning the
wrong businesses.
"""

from __future__ import annotations

import re

from app.domains.taxonomy.seed import load_seed, seed_index

OVERTURE_CATEGORIES: dict[str, tuple[str, ...]] = {
    # Agriculture and animals
    "agri_supply": ("farm_equipment_and_supply", "farming_equipment_and_supply_store",
                    "livestock_feed_and_supply_store"),
    "crop_farm": ("farm",),
    "fishery": ("fish_farm", "fish_farm_hatchery"),
    "livestock_poultry": ("livestock_breeder", "dairy_farm"),
    "pet_grooming": ("pet_groomer", "pet_boarding"),
    "veterinary": ("veterinarian", "veterinary_care", "animal_hospital"),
    # Automotive
    "auto_repair": ("automotive_repair", "auto_body_shop"),
    "car_wash": ("car_wash", "auto_detailing"),
    "motorcycle_repair": ("motorcycle_repair",),
    "vehicle_rental": ("car_rental_service", "truck_rental_service", "motorcycle_rental_service"),
    "vulcanizing": ("tire_dealer_and_repair", "tire_shop"),
    # Beauty and fitness
    "aesthetic_clinic": ("skin_care_and_makeup", "medical_spa", "eyelash_service", "beauty_salon"),
    "barbershop": ("barber",),
    "fitness": ("gym", "fitness_studio", "fitness_trainer", "yoga_studio"),
    "hair_salon": ("hair_salon", "hair_stylist"),
    "nail_salon": ("nail_salon",),
    "spa_massage": ("spa", "day_spa", "massage_therapy"),
    # Education
    "arts_school": ("music_school", "dance_studio", "art_school", "drama_school"),
    "school": ("school", "preschool", "elementary_school", "middle_school", "high_school", "private_school"),
    "training_center": ("driving_school", "language_school", "vocational_and_technical_school"),
    "tutorial": ("tutoring_service", "private_tutor"),
    # Food and drink
    "bakery": ("bakery",),
    "bar": ("bar", "pub"),
    "cafe": ("cafe", "coffee_shop"),
    "carinderia": ("cafeteria", "comfort_food_restaurant"),
    "catering": ("caterer",),
    "food_stall": ("food_truck_stand",),
    "home_food": (),
    "restaurant": ("restaurant",),
    # Health
    "dental_clinic": ("dental_clinic",),
    "diagnostic_lab": ("laboratory_testing", "diagnostics_imaging_or_lab_service"),
    "medical_clinic": ("doctors_office", "public_health_clinic", "pediatric_clinic"),
    "optical": ("eyewear_store", "optometry", "vision_or_eye_care_clinic"),
    "physical_therapy": ("physical_therapy",),
    # Home services and construction
    "aircon_service": ("hvac_service",),
    "appliance_repair": ("appliance_repair_service",),
    "cleaning_services": ("cleaning_service", "home_cleaning", "office_cleaning", "pest_control_service"),
    "electrical": ("electrician",),
    "general_contractor": ("contractor", "building_contractor"),
    "interior_landscape": ("interior_design", "landscaping", "landscape_architect"),
    "metal_wood_works": ("welder", "metal_fabricator", "carpenter"),
    "plumbing": ("plumbing",),
    # Hospitality and events
    "event_services": ("party_and_event_planning", "wedding_planning"),
    "event_venue": ("event_venue",),
    "hotel_inn": ("hotel", "inn", "bed_and_breakfast", "hostel"),
    "resort": ("resort",),
    "travel_agency": ("travel_agent", "tour_operator"),
    # Making things
    "food_manufacturing": (),
    "furniture_making": ("furniture_manufacturer",),
    "garments": ("apparel_manufacturer",),
    "handicrafts": (),
    # Personal and community
    "childcare": ("child_care_and_day_care", "day_care_preschool"),
    "courier_logistics": ("courier_and_delivery_service", "freight_and_cargo_service", "mover"),
    "funeral_services": ("funeral_service",),
    "laundry": ("laundry_service", "laundromat", "dry_cleaning"),
    "religious_community": ("place_of_worship",),
    "tailoring": ("tailor", "sewing_and_alterations"),
    # Professional
    "accounting": ("accountant", "bookkeeper"),
    "architecture_engineering": ("architect", "engineering_service", "civil_engineer", "structural_engineer"),
    "consulting": ("business_consulting",),
    "insurance_finance": ("insurance_agency", "financial_advising"),
    "law_office": ("attorney_or_law_firm",),
    "notary": ("notary_public",),
    "real_estate": ("real_estate_agent", "real_estate_service"),
    # Retail
    "auto_parts": ("auto_parts_store", "motorcycle_parts_store"),
    "bigasan": (),
    "clothing": ("clothing_store",),
    "convenience_store": ("convenience_store",),
    "electronics_retail": ("electronics_store", "mobile_phone_store", "computer_store"),
    "florist": ("florist",),
    "furniture_home": ("furniture_store",),
    "grocery": ("grocery_store",),
    "hardware": ("hardware_store",),
    "lpg_dealer": (),
    "pet_supplies": ("pet_store",),
    "pharmacy": ("pharmacy", "drugstore"),
    "produce_retail": ("greengrocer", "butcher_shop", "fishmonger", "seafood_market", "farmers_market"),
    "sari_sari": ("convenience_store",),
    "school_office_supplies": ("cards_and_stationery_store", "business_office_supplies_and_stationery", "bookstore"),
    "ukay_ukay": ("second_hand_clothing_store", "second_hand_store"),
    "water_refilling": (),
    # Technology and creative
    "internet_cafe": ("internet_cafe",),
    "it_services": ("it_service_and_computer_repair", "it_consultant"),
    "marketing_agency": ("marketing_agency", "advertising_agency", "graphic_designer"),
    "phone_repair": ("mobile_phone_repair",),
    "photo_video": ("photography_service", "videographer"),
    "printing": ("printing_service", "commercial_printer"),
    "saas": (),
    "web_development": ("web_designer", "software_development"),
    # Wholesale
    "wholesale_food": ("wholesale_grocer", "produce_wholesaler", "meat_wholesaler", "seafood_wholesaler"),
    "wholesale_general": ("wholesaler",),
}


def overture_names_for(category: str | None) -> list[str]:
    """Overture category names for a campaign category: "dental clinic" -> ["dental_clinic"].

    An Overture name written as it is ("tapas_bar") is used directly; [] when nothing fits."""
    text = (category or "").strip()
    if not text:
        return []
    if re.fullmatch(r"[a-z0-9]+(_[a-z0-9]+)+", text):
        return [text]
    matches = seed_index().search(text, limit=1)
    if not matches:
        return []
    key = matches[0].node_key
    if key in OVERTURE_CATEGORIES:
        return list(OVERTURE_CATEGORIES[key])
    children = [n.key for n in load_seed().nodes if n.parent_key == key]  # a broad group: all its types
    return list(dict.fromkeys(name for child in children for name in OVERTURE_CATEGORIES.get(child, ())))
