"""States, provinces and territories, for countries where a city alone says neither which city nor what time it is.

"Springfield" is dozens of American cities, and the United States, Canada and Australia each span several time
zones, so a campaign there may name a region ("Springfield, Illinois") and quiet hours follow it. A region split
between zones lists both, and a business whose region isn't known gets every zone of its country: outreach then
waits until it is a decent hour in all of them.
"""

from __future__ import annotations

from app.domains.geo.countries import country_or_home

_ET, _CT, _MT, _PT = "America/New_York", "America/Chicago", "America/Denver", "America/Los_Angeles"
_TO, _WI, _ED, _HA = "America/Toronto", "America/Winnipeg", "America/Edmonton", "America/Halifax"
_SY, _AD = "Australia/Sydney", "Australia/Adelaide"

# country -> region code -> (name, time zones)
REGIONS: dict[str, dict[str, tuple[str, tuple[str, ...]]]] = {
    "US": {
        "AL": ("Alabama", (_CT,)), "AK": ("Alaska", ("America/Anchorage", "America/Adak")),
        "AZ": ("Arizona", ("America/Phoenix", _MT)), "AR": ("Arkansas", (_CT,)), "CA": ("California", (_PT,)),
        "CO": ("Colorado", (_MT,)), "CT": ("Connecticut", (_ET,)), "DE": ("Delaware", (_ET,)),
        "DC": ("District of Columbia", (_ET,)), "FL": ("Florida", (_ET, _CT)), "GA": ("Georgia", (_ET,)),
        "HI": ("Hawaii", ("Pacific/Honolulu",)), "ID": ("Idaho", (_MT, _PT)), "IL": ("Illinois", (_CT,)),
        "IN": ("Indiana", (_ET, _CT)), "IA": ("Iowa", (_CT,)), "KS": ("Kansas", (_CT, _MT)),
        "KY": ("Kentucky", (_ET, _CT)), "LA": ("Louisiana", (_CT,)), "ME": ("Maine", (_ET,)),
        "MD": ("Maryland", (_ET,)), "MA": ("Massachusetts", (_ET,)), "MI": ("Michigan", (_ET, _CT)),
        "MN": ("Minnesota", (_CT,)), "MS": ("Mississippi", (_CT,)), "MO": ("Missouri", (_CT,)),
        "MT": ("Montana", (_MT,)), "NE": ("Nebraska", (_CT, _MT)), "NV": ("Nevada", (_PT, _MT)),
        "NH": ("New Hampshire", (_ET,)), "NJ": ("New Jersey", (_ET,)), "NM": ("New Mexico", (_MT,)),
        "NY": ("New York", (_ET,)), "NC": ("North Carolina", (_ET,)), "ND": ("North Dakota", (_CT, _MT)),
        "OH": ("Ohio", (_ET,)), "OK": ("Oklahoma", (_CT,)), "OR": ("Oregon", (_PT, _MT)),
        "PA": ("Pennsylvania", (_ET,)), "PR": ("Puerto Rico", ("America/Puerto_Rico",)),
        "RI": ("Rhode Island", (_ET,)), "SC": ("South Carolina", (_ET,)), "SD": ("South Dakota", (_CT, _MT)),
        "TN": ("Tennessee", (_CT, _ET)), "TX": ("Texas", (_CT, _MT)), "UT": ("Utah", (_MT,)),
        "VT": ("Vermont", (_ET,)), "VA": ("Virginia", (_ET,)), "WA": ("Washington", (_PT,)),
        "WV": ("West Virginia", (_ET,)), "WI": ("Wisconsin", (_CT,)), "WY": ("Wyoming", (_MT,)),
    },
    "CA": {
        "AB": ("Alberta", (_ED,)), "BC": ("British Columbia", ("America/Vancouver", _ED)),
        "MB": ("Manitoba", (_WI,)), "NB": ("New Brunswick", ("America/Moncton",)),
        "NL": ("Newfoundland and Labrador", ("America/St_Johns", "America/Goose_Bay")),
        "NS": ("Nova Scotia", (_HA,)), "NT": ("Northwest Territories", (_ED,)),
        "NU": ("Nunavut", ("America/Iqaluit", _WI, _ED)), "ON": ("Ontario", (_TO, _WI)),
        "PE": ("Prince Edward Island", (_HA,)), "QC": ("Quebec", (_TO, _HA)),
        "SK": ("Saskatchewan", ("America/Regina", _ED)), "YT": ("Yukon", ("America/Whitehorse",)),
    },
    "AU": {
        "ACT": ("Australian Capital Territory", (_SY,)), "NSW": ("New South Wales", (_SY, _AD)),
        "NT": ("Northern Territory", ("Australia/Darwin",)), "QLD": ("Queensland", ("Australia/Brisbane",)),
        "SA": ("South Australia", (_AD,)), "TAS": ("Tasmania", ("Australia/Hobart",)),
        "VIC": ("Victoria", ("Australia/Melbourne",)), "WA": ("Western Australia", ("Australia/Perth",)),
    },
}


def region_code(country: str | None, value: str | None) -> str | None:
    """'Illinois', 'il' or 'US-IL' -> 'IL'; None when it is no region of `country`."""
    regions = REGIONS.get((country or "").upper())
    text = (value or "").strip()
    if not regions or not text:
        return None
    code = text.upper().removeprefix(f"{(country or '').upper()}-")
    if code in regions:
        return code
    return next((c for c, (name, _) in regions.items() if name.lower() == text.lower()), None)


def region_name(country: str | None, value: str | None) -> str | None:
    code = region_code(country, value)
    return REGIONS[(country or "").upper()][code][0] if code else None


def split_place(place: str | None, country: str | None) -> tuple[str | None, str | None]:
    """'Springfield, Illinois' -> ('Springfield', 'IL') where regions are known; elsewhere the city as it is.

    ValueError when what follows the comma isn't a region: a sweep must not quietly search the wrong place."""
    text = " ".join((place or "").split())
    if not text or (country or "").upper() not in REGIONS or "," not in text:
        return text or None, None
    city, _, region = (p.strip() for p in text.rpartition(","))
    code = region_code(country, region)
    if not code or not city:
        raise ValueError(f"{region or place!r} is not a state, province or territory of "
                         f"{country_or_home(country).name}")
    return city, code


def zones_for(country: str | None, region: str | None = None) -> tuple[str, ...]:
    """Every time zone it might be: the region's, or all of the country's when the region isn't known."""
    place = country_or_home(country)
    regions = REGIONS.get(place.code)
    if not regions:
        return (place.timezone,)
    code = region_code(place.code, region)
    if code:
        return regions[code][1]
    return tuple(dict.fromkeys(z for _, zones in regions.values() for z in zones))
