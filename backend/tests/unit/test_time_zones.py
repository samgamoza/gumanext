"""Which clock a business is on, and what its opening hours mean when the clocks change."""

from datetime import UTC, date, datetime

import pytest

from app.domains.booking.availability import BookingRules, available_slots, is_bookable
from app.domains.geo.timezones import likely_zones, zone_choices

DAILY = {d: [["09:00", "17:00"]] for d in ("mon", "tue", "wed", "thu", "fri", "sat", "sun")}
NIGHTS = {d: [["00:00", "05:00"]] for d in DAILY}


@pytest.mark.parametrize(("place", "zone"), [
    (("PH", "Bulacan", "Malolos"), "Asia/Manila"),
    ((None, None, None), "Asia/Manila"),  # no country recorded: the home country
    (("GB", None, "Bristol"), "Europe/London"),
    (("US", "Illinois", "Springfield"), "America/Chicago"),
    (("US", "OR", "Portland"), "America/Los_Angeles"),
    (("US", "ME", "Portland"), "America/New_York"),
    (("US", "Texas", "El Paso"), "America/Denver"),
    (("US", "TX", "Austin"), "America/Chicago"),
    (("US", None, "Springfield", "12 Main St, Springfield, IL 62701"), "America/Chicago"),
    (("US", None, "Washington", "1 K St NW, Washington, DC 20001"), "America/New_York"),
    (("CA", "Ontario", "Toronto"), "America/Toronto"),
    (("CA", None, "Halifax", "5 Water St, Halifax, NS B3J 1A1"), "America/Halifax"),
    (("AU", "New South Wales", "Sydney"), "Australia/Sydney"),
    (("AU", "WA", "Perth"), "Australia/Perth"),
    (("ES", "Las Palmas", "Arrecife"), "Atlantic/Canary"),
    (("ES", None, "Madrid"), "Europe/Madrid"),
])
def test_the_zone_is_known_from_the_address(place, zone):
    assert likely_zones(*place) == (zone,)
    assert zone in zone_choices(place[0])


@pytest.mark.parametrize("place", [
    ("US", None, "Springfield"),  # dozens of them
    ("US", None, "Washington", "12 Elm St, Washington"),  # the city or the state
    ("US", "Texas", "Fort Stockton"), ("CA", "Ontario", "Atikokan"), ("AU", None, "Richmond"),
])
def test_more_than_one_zone_is_left_for_the_owner_to_settle(place):
    zones = likely_zones(*place)
    assert len(zones) > 1 and set(zones) <= set(zone_choices(place[0], zones))


def test_a_state_split_in_two_offers_its_own_zones_first():
    assert zone_choices("US", likely_zones("US", "Texas"))[:2] == ["America/Chicago", "America/Denver"]
    assert zone_choices("US", likely_zones("US"))[0] == "America/New_York"
    assert zone_choices("PH") == ["Asia/Manila"] and zone_choices("GB") == ["Europe/London"]
    assert likely_zones("JP") == () and "Asia/Tokyo" in zone_choices("JP")  # a country we don't cover yet


@pytest.mark.parametrize(("zone", "before", "after", "opens_before", "opens_after"), [
    ("Asia/Manila", date(2027, 3, 12), date(2027, 3, 15), 1, 1),  # no daylight saving
    ("America/Chicago", date(2027, 3, 12), date(2027, 3, 15), 15, 14),  # the clocks changed on 14 March
    ("Europe/London", date(2027, 3, 26), date(2027, 3, 29), 9, 8),  # and on 28 March
    ("America/Chicago", date(2026, 10, 30), date(2026, 11, 2), 14, 15),
    ("Europe/London", date(2026, 10, 23), date(2026, 10, 26), 8, 9),
])
def test_nine_o_clock_stays_nine_o_clock_when_the_clocks_change(zone, before, after, opens_before, opens_after):
    rules = BookingRules(timezone=zone, weekly_hours=DAILY)
    now = datetime(before.year, before.month, before.day, tzinfo=UTC)
    now = now.replace(day=before.day - 2)
    for day, hour in ((before, opens_before), (after, opens_after)):
        slots = available_slots(rules, day, 60, [], now)
        assert [slots[0].strftime("%H:%M"), slots[-1].strftime("%H:%M")] == ["09:00", "16:00"]
        assert slots[0].astimezone(UTC).hour == hour and len(slots) == 15


def test_the_hour_the_clocks_skip_or_repeat():
    rules = BookingRules(timezone="America/New_York", weekly_hours=NIGHTS, lead_time_hours=0)
    now = datetime(2027, 3, 10, tzinfo=UTC)
    spring = available_slots(rules, date(2027, 3, 14), 30, [], now)
    assert [s.strftime("%H:%M") for s in spring] == ["00:00", "00:30", "01:00", "01:30", "03:00", "03:30", "04:00",
                                                     "04:30"]  # there is no 2:30 that night
    autumn = available_slots(rules, date(2026, 11, 1), 30, [], datetime(2026, 10, 28, tzinfo=UTC))
    labels = [s.strftime("%H:%M") for s in autumn]
    assert len(labels) == len(set(labels)) == 10  # 1:30 happens twice; only the first is offered
    assert is_bookable(rules, datetime(2026, 11, 1, 5, 30, tzinfo=UTC), 30, [], datetime(2026, 10, 28, tzinfo=UTC))
    assert not is_bookable(rules, datetime(2026, 11, 1, 6, 30, tzinfo=UTC), 30, [],
                           datetime(2026, 10, 28, tzinfo=UTC))
    # Two real hours: a booking at 1:00 that lasts two hours ends at 2:00 on the clock, not 3:00.
    long = available_slots(rules, date(2026, 11, 1), 120, [], datetime(2026, 10, 28, tzinfo=UTC))
    assert long[-1].strftime("%H:%M") == "03:00"
