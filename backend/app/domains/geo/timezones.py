"""Which clock a business runs on, worked out from where it is.

Most countries have one time zone, so the country settles it. The United States, Canada and Australia have several:
there the state or province settles it, or the city when the state itself is split. When what we know leaves more than
one zone open, nothing is guessed: `likely_zones` returns them all and the owner picks theirs.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from zoneinfo import ZoneInfo, available_timezones

from app.domains.geo.countries import COUNTRIES, HOME_COUNTRY, country_or_home
from app.domains.geo.regions import REGIONS, region_code, zones_for

# Islands on another clock than the rest of their country. A name found in the address means that clock.
_ISLANDS: dict[str, tuple[str, re.Pattern[str]]] = {
    "ES": ("Atlantic/Canary", re.compile(r"\b(canar\w*|canary islands|tenerife|las palmas|lanzarote|fuerteventura|"
                                         r"la gomera|el hierro)\b", re.I)),
    "PT": ("Atlantic/Azores", re.compile(r"\b(a[cç]ores|azores|ponta delgada|angra do hero[ií]smo)\b", re.I)),
    "NZ": ("Pacific/Chatham", re.compile(r"\bchatham islands?\b", re.I)),
}

# Larger cities of the states and provinces that are split between two clocks: (country, region) -> zone -> cities.
_CITIES: dict[tuple[str, str], dict[str, str]] = {
    ("US", "AK"): {"America/Anchorage": "anchorage fairbanks juneau wasilla"},
    ("US", "AZ"): {"America/Phoenix": "phoenix tucson mesa chandler gilbert glendale scottsdale peoria tempe surprise "
                                      "yuma flagstaff"},
    ("US", "FL"): {"America/New_York": "jacksonville miami tampa orlando st._petersburg hialeah tallahassee "
                                       "fort_lauderdale gainesville sarasota west_palm_beach naples",
                   "America/Chicago": "pensacola panama_city destin fort_walton_beach"},
    ("US", "ID"): {"America/Denver": "boise meridian nampa idaho_falls caldwell pocatello twin_falls",
                   "America/Los_Angeles": "coeur_d'alene lewiston moscow"},
    ("US", "IN"): {"America/New_York": "indianapolis fort_wayne south_bend carmel fishers bloomington",
                   "America/Chicago": "evansville gary hammond"},
    ("US", "KS"): {"America/Chicago": "wichita overland_park kansas_city olathe topeka lawrence"},
    ("US", "KY"): {"America/New_York": "louisville lexington covington frankfort",
                   "America/Chicago": "bowling_green owensboro paducah"},
    ("US", "MI"): {"America/New_York": "detroit grand_rapids warren sterling_heights ann_arbor lansing dearborn flint "
                                       "kalamazoo"},
    ("US", "NE"): {"America/Chicago": "omaha lincoln bellevue grand_island", "America/Denver": "scottsbluff"},
    ("US", "NV"): {"America/Los_Angeles": "las_vegas henderson reno north_las_vegas sparks carson_city"},
    ("US", "ND"): {"America/Chicago": "fargo bismarck grand_forks minot", "America/Denver": "dickinson"},
    ("US", "OR"): {"America/Los_Angeles": "portland salem eugene gresham hillsboro bend beaverton medford"},
    ("US", "SD"): {"America/Chicago": "sioux_falls aberdeen brookings", "America/Denver": "rapid_city"},
    ("US", "TN"): {"America/Chicago": "nashville memphis clarksville murfreesboro franklin jackson",
                   "America/New_York": "knoxville chattanooga johnson_city kingsport"},
    ("US", "TX"): {"America/Chicago": "houston san_antonio dallas austin fort_worth arlington corpus_christi plano "
                                      "lubbock laredo irving garland frisco mckinney amarillo waco",
                   "America/Denver": "el_paso"},
    ("CA", "BC"): {"America/Vancouver": "vancouver surrey burnaby richmond victoria kelowna nanaimo kamloops "
                                        "abbotsford"},
    ("CA", "NL"): {"America/St_Johns": "st._john's mount_pearl corner_brook gander",
                   "America/Goose_Bay": "happy_valley-goose_bay"},
    ("CA", "NU"): {"America/Iqaluit": "iqaluit"},
    ("CA", "ON"): {"America/Toronto": "toronto ottawa mississauga brampton hamilton london markham vaughan kitchener "
                                      "windsor oakville burlington barrie guelph kingston waterloo thunder_bay",
                   "America/Winnipeg": "kenora"},
    ("CA", "QC"): {"America/Toronto": "montreal montréal quebec québec quebec_city laval gatineau longueuil sherbrooke "
                                      "trois-rivières"},
    ("CA", "SK"): {"America/Regina": "saskatoon regina prince_albert moose_jaw", "America/Edmonton": "lloydminster"},
    ("AU", "NSW"): {"Australia/Sydney": "sydney newcastle wollongong parramatta gosford albury wagga_wagga tamworth",
                    "Australia/Adelaide": "broken_hill"},
}
_CITY_ZONES = {(place, city.replace("_", " ")): zone for place, zones in _CITIES.items()
               for zone, cities in zones.items() for city in cities.split()}

_POSTCODE = {"US": r"\d{5}(?:-\d{4})?", "CA": r"[A-Za-z]\d[A-Za-z][ -]?\d[A-Za-z]\d", "AU": r"\d{4}"}


def _region_in(text: str | None, country: str) -> str | None:
    """The state or province at the end of a written address: "12 Main St, Springfield, IL 62701" -> IL."""
    for part in reversed((text or "").split(",")):
        part, postcodes = re.subn(rf"\s*\b{_POSTCODE[country]}\s*$", "", part.strip())
        if not part:
            continue
        last = part.split()[-1]
        if last.isupper() and region_code(country, last) == last:
            return last
        # A whole name is only taken in front of a postcode: "Washington" alone is as likely the city.
        if postcodes and (code := region_code(country, part)):
            return code
    return None


def likely_zones(country: str | None, province: str | None = None, city: str | None = None,
                 address: str | None = None) -> tuple[str, ...]:
    """Every time zone the business may be in. Exactly one means that we know. Empty: a country we don't cover."""
    code = (country or HOME_COUNTRY).strip().upper()
    if code not in COUNTRIES:
        return ()
    if code in _ISLANDS:
        zone, names = _ISLANDS[code]
        if any(names.search(text) for text in (province, city, address) if text):
            return (zone,)
    if code not in REGIONS:
        return zones_for(code)
    region = region_code(code, province) or _region_in(address, code) or _region_in(city, code)
    if region:
        town = (city or "").split(",")[0].strip().lower().replace("saint ", "st. ").replace("st ", "st. ")
        if zone := _CITY_ZONES.get(((code, region), town)):
            return (zone,)
    return zones_for(code, region)


def zone_choices(country: str | None, likely: tuple[str, ...] = ()) -> list[str]:
    """What an owner can pick from: the zones of their country. The likely ones come first when we have an idea, then
    the one most people there live in, then from east to west."""
    code = (country or HOME_COUNTRY).strip().upper()
    if code not in COUNTRIES:
        return sorted(z for z in available_timezones() if "/" in z and not z.startswith("Etc/"))
    islands = (_ISLANDS[code][0],) if code in _ISLANDS else ()
    now = datetime.now(UTC)
    every = sorted({*zones_for(code), *islands}, key=lambda z: (-now.astimezone(ZoneInfo(z)).utcoffset(), z))
    idea = likely if len(likely) < len(zones_for(code)) else ()
    return list(dict.fromkeys((*idea, country_or_home(code).timezone, *every)))
