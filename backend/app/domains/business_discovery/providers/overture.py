"""Overture Maps Places: an open, worldwide dataset of businesses, most with a phone number or website.

Overture publishes a release every month as GeoParquet files on a public bucket. DuckDB reads only the parts
that cover one city, so a sweep never downloads the dataset. The city's slice is read once and kept for the
campaign's other categories: ten categories in a town cost one read.

Licences: every source in the places theme is permissive (CDLA Permissive 2.0, Apache 2.0 for Foursquare, CC0
for AllThePlaces) and none is share-alike. Which ones apply differs by record, so each business keeps its own
(`license`). See docs/EUROPE_CAMPAIGNS.md for attribution.

The city's outline comes from OpenStreetMap's Nominatim, one request per city, identified by User-Agent as its
usage policy asks.
"""

from __future__ import annotations

import math
import re
import threading
from collections.abc import Callable
from typing import Any, Protocol

import httpx

from app.domains.business_discovery.providers.base import (
    DiscoveredBusiness,
    DiscoveryError,
    DiscoveryQuery,
    DiscoveryQuotaExceeded,
    usable_email,
)
from app.domains.geo.regions import region_name, split_place
from app.domains.taxonomy.overture_categories import overture_names_for

CATALOG = "https://stac.overturemaps.org/catalog.json"
BUCKET = "s3://overturemaps-us-west-2/release"
NOMINATIM = "https://nominatim.openstreetmap.org/search"
MIN_CONFIDENCE = 0.5  # Overture's own estimate that the place exists
MAX_SPAN_DEGREES = 2.0  # wider than this is a region, not a city
READ_TIMEOUT_SECONDS = 180.0
_FILE = re.compile(r"^part-[A-Za-z0-9-]+-c000\.zstd\.parquet$")
_RELEASE = re.compile(r"^\d{4}-\d{2}-\d{2}\.\d+$")

Bounds = tuple[float, float, float, float]  # west, south, east, north


class PlacesReader(Protocol):
    """Reads one city's places, then answers category searches from them."""

    def load(self, release: str, bounds: Bounds, country: str, files: list[str]) -> None: ...

    def search(self, names: list[str], city_names: list[str], limit: int) -> list[dict[str, Any]]: ...

    def lookalikes(self, phones: list[str], sites: list[str], words: list[str]) -> list[dict[str, Any]]: ...

    def coverage(self) -> dict[str, int]: ...


class DuckDbPlacesReader:
    """The real reader. DuckDB is imported on first use: only a worker running a sweep needs it."""

    def __init__(self, extension_dir: str | None = None, timeout: float = READ_TIMEOUT_SECONDS) -> None:
        self.extension_dir = extension_dir
        self.timeout = timeout
        self._con: Any = None

    def _connection(self) -> Any:
        if self._con is None:
            import duckdb

            config = {"memory_limit": "1GB", "threads": 4}
            if self.extension_dir:
                config["extension_directory"] = self.extension_dir
            con = duckdb.connect(config=config)
            try:
                con.execute("LOAD httpfs")
            except duckdb.Error:  # first use on this machine
                con.execute("INSTALL httpfs")
                con.execute("LOAD httpfs")
            con.execute("SET s3_region='us-west-2'")
            con.execute("SET enable_progress_bar=false")
            self._con = con
        return self._con

    def load(self, release: str, bounds: Bounds, country: str, files: list[str]) -> None:
        """`files`: the ones covering the city; [] reads them all, which finds the same places more slowly."""
        import duckdb

        if not _RELEASE.fullmatch(release):  # it becomes part of a path
            raise DiscoveryError(f"unexpected Overture release name: {release!r}")
        folder = f"{BUCKET}/{release}/theme=places/type=place"
        paths = ", ".join(f"'{folder}/{name}'" for name in files if _FILE.fullmatch(name)) or f"'{folder}/*'"
        west, south, east, north = bounds
        con = self._connection()
        timer = threading.Timer(self.timeout, con.interrupt)
        timer.start()
        try:
            con.execute(
                f"""CREATE OR REPLACE TEMP TABLE city AS
                SELECT id, names.primary AS name, confidence, phones[1] AS phone, websites[1] AS website,
                       emails[1] AS email, socials, addresses[1] AS address, taxonomy.hierarchy AS hierarchy,
                       taxonomy.primary AS category, (bbox.xmin + bbox.xmax) / 2 AS lon,
                       (bbox.ymin + bbox.ymax) / 2 AS lat,
                       list_sort(list_distinct(list_transform(sources, lambda s: s.license))) AS licenses
                FROM read_parquet([{paths}])
                WHERE bbox.xmin BETWEEN $west AND $east AND bbox.ymin BETWEEN $south AND $north
                  AND confidence >= $confidence AND names.primary IS NOT NULL
                  AND operating_status IS DISTINCT FROM 'permanently_closed'
                  AND addresses[1].country = $country""",
                {"west": west, "east": east, "south": south, "north": north, "confidence": MIN_CONFIDENCE,
                 "country": country})
        except duckdb.InterruptException as exc:
            raise DiscoveryError(f"Overture took longer than {self.timeout:.0f} seconds for this city") from exc
        except duckdb.Error as exc:
            raise DiscoveryError(f"Overture read failed: {str(exc)[:200]}") from exc
        finally:
            timer.cancel()

    def search(self, names: list[str], city_names: list[str], limit: int) -> list[dict[str, Any]]:
        # The named city before its neighbours (the outline is a box), businesses we can phone before the rest,
        # and those without a website first: they are who the free website is for, and a sweep has a limit.
        cursor = self._connection().execute(
            """SELECT * EXCLUDE (hierarchy) FROM city WHERE list_has_any(hierarchy, $names::VARCHAR[])
            ORDER BY list_contains($cities::VARCHAR[], lower(address.locality)) IS TRUE DESC,
                     phone IS NOT NULL DESC, website IS NULL DESC, confidence DESC, id LIMIT $limit""",
            {"names": names, "cities": [c.lower() for c in city_names], "limit": limit})
        columns = [c[0] for c in cursor.description]
        return [dict(zip(columns, row, strict=True)) for row in cursor.fetchall()]


    def lookalikes(self, phones: list[str], sites: list[str], words: list[str]) -> list[dict[str, Any]]:
        """Places that share a phone (digits), a website or a name word (plain lower case) with any given one."""
        cursor = self._connection().execute(
            """SELECT * EXCLUDE (hierarchy, socials) FROM city
            WHERE list_contains($phones::VARCHAR[], regexp_replace(phone, '[^0-9]', '', 'g'))
               OR list_contains($sites::VARCHAR[],
                    regexp_extract(lower(website), '^(?:https?://)?(?:www\\.)?([^/:?#]+)', 1))
               OR list_has_any($words::VARCHAR[], string_split_regex(strip_accents(replace(replace(replace(replace(
                    regexp_replace(lower(name), '[''’`´.]', '', 'g'), 'ø', 'o'), 'æ', 'ae'), 'å', 'a'), 'ß', 'ss')),
                    '[^a-z0-9]+'))""",
            {"phones": phones, "sites": sites, "words": words})
        columns = [c[0] for c in cursor.description]
        return [dict(zip(columns, row, strict=True)) for row in cursor.fetchall()]

    def coverage(self) -> dict[str, int]:
        places, phones, emails = self._connection().execute(
            "SELECT count(*), count(phone), count(email) FROM city").fetchone()
        return {"places": places, "phones": phones, "emails": emails}


def _get_json(client: httpx.Client, url: str, params: dict[str, Any] | None, user_agent: str, what: str) -> Any:
    try:
        response = client.get(url, params=params, headers={"User-Agent": user_agent}, timeout=20.0)
    except httpx.HTTPError as exc:
        raise DiscoveryError(f"{what} request failed: {exc}") from exc
    if response.status_code == 429:
        raise DiscoveryQuotaExceeded(f"{what} rate limit (429); wait before the next query")
    if response.status_code != 200:
        raise DiscoveryError(f"{what} error {response.status_code}")
    try:
        return response.json()
    except ValueError as exc:
        raise DiscoveryError(f"{what} returned invalid JSON") from exc


def map_place(place: dict[str, Any], query: DiscoveryQuery) -> DiscoveredBusiness | None:
    name = str(place.get("name") or "").strip()
    if not 2 <= len(name) <= 255:
        return None
    address = place.get("address") or {}
    street = ", ".join(p for p in (address.get("freeform"), address.get("postcode")) if p)
    website = place.get("website")
    facebook = next((s for s in place.get("socials") or [] if s and "facebook.com" in s), None)
    phone = place.get("phone")
    asked, region = split_place(query.city, query.country)
    city = str(address.get("locality") or asked or "")[:120]
    return DiscoveredBusiness(
        name=name,
        source="overture",
        category=query.category or place.get("category"),
        address=street or None,
        city=(city.title() if city.isupper() else city) or None,
        province=region_name(query.country, address.get("region") or region),
        phone=phone if phone and len(phone) <= 32 else None,
        email=usable_email(place.get("email")),
        website=website if website and len(website) <= 500 else None,
        facebook=facebook if facebook and len(facebook) <= 500 else None,
        latitude=place.get("lat"),
        longitude=place.get("lon"),
        place_id=f"overture:{place.get('id')}",
        country=query.country.upper(),
        license=", ".join(x for x in place.get("licenses") or [] if x)[:120] or None,
    )


class OvertureDiscoveryProvider:
    id = "overture"
    name = "Overture Maps (open data)"

    def __init__(self, client: httpx.Client, *, user_agent: str, extension_dir: str | None = None,
                 reader_factory: Callable[[], PlacesReader] | None = None) -> None:
        self.client = client
        self.user_agent = user_agent
        self.reader = reader_factory() if reader_factory else DuckDbPlacesReader(extension_dir)
        self._release: str | None = None
        self._extents: list[tuple[list[float], str]] | None = None  # each file's box, and where it is described
        self._loaded: tuple[str, str] | None = None  # (country, city) the reader holds
        self._city_names: list[str] = []

    def _latest_release(self) -> str:
        """Old releases are deleted after a couple of months, so the current one is looked up, never fixed."""
        if self._release is None:
            latest = str(_get_json(self.client, CATALOG, None, self.user_agent, "Overture catalog").get("latest") or "")
            if not _RELEASE.fullmatch(latest):
                raise DiscoveryError("Overture's catalog names no current release")
            self._release = latest
        return self._release

    def _files_for(self, release: str, bounds: Bounds) -> list[str]:
        """The one or two files (of sixteen) that cover the city, from Overture's catalog: three times faster than
        opening them all. [] when the catalog isn't as expected, so that every file is read instead."""
        west, south, east, north = bounds

        def touches(box: list[float]) -> bool:
            return box[0] <= east and box[2] >= west and box[1] <= north and box[3] >= south

        catalog = f"{CATALOG.rsplit('/', 1)[0]}/{release}/places/place/collection.json"
        try:
            if self._extents is None:
                about = _get_json(self.client, catalog, None, self.user_agent, "Overture catalog")
                boxes = about["extent"]["spatial"]["bbox"][1:]  # the first is the whole world's
                items = [link["href"] for link in about["links"] if link["rel"] == "item"]
                self._extents = list(zip(boxes, items, strict=True))
            names = []
            for box, item in self._extents:
                if not touches(box):
                    continue
                url = str(httpx.URL(catalog).join(item))
                if not url.startswith(CATALOG.rsplit("/", 1)[0] + "/"):
                    return []
                found = _get_json(self.client, url, None, self.user_agent, "Overture catalog")
                if found["bbox"] != box:  # the two lists aren't in the same order after all
                    return []
                names.append(found["assets"]["aws"]["href"].rsplit("/", 1)[1])
            return names if all(_FILE.fullmatch(n) for n in names) else []
        except (DiscoveryError, KeyError, IndexError, TypeError, ValueError):
            return []

    def _outline(self, place: str, country: str) -> tuple[Bounds, list[str]]:
        city, region = split_place(place, country)
        params = {"city": city, "countrycodes": country.lower(), "format": "jsonv2", "limit": 1}
        if region:
            params["state"] = region_name(country, region)
        found = _get_json(self.client, NOMINATIM, params, self.user_agent, "City lookup")
        if not found:
            raise DiscoveryError(f"no city called {place!r} was found in {country}")
        found_place = found[0]
        try:
            south, north, west, east = (float(v) for v in found_place["boundingbox"])
        except (KeyError, TypeError, ValueError) as exc:
            raise DiscoveryError(f"no outline is known for {place!r}") from exc
        if not all(map(math.isfinite, (south, north, west, east))) \
                or north - south > MAX_SPAN_DEGREES or east - west > MAX_SPAN_DEGREES:
            raise DiscoveryError(f"{place!r} matches an area too large for one city; name a city inside it")
        return (west, south, east, north), list(dict.fromkeys([str(city), str(found_place.get("name") or city)]))

    def open_city(self, city: str, country: str) -> None:
        """Read the city's places, unless they are the ones already held."""
        country = country.upper()
        if self._loaded != (country, city):
            self._loaded = None
            bounds, city_names = self._outline(city, country)
            release = self._latest_release()
            self.reader.load(release, bounds, country, self._files_for(release, bounds))
            self._loaded, self._city_names = (country, city), city_names

    def lookalikes(self, phones: list[str], sites: list[str], words: list[str]) -> list[dict[str, Any]]:
        return self.reader.lookalikes(phones, sites, words)

    def coverage(self) -> dict[str, int]:
        return self.reader.coverage()

    def discover(self, query: DiscoveryQuery) -> list[DiscoveredBusiness]:
        if not query.city:
            raise DiscoveryError("Overture discovery needs a city")
        names = overture_names_for(query.category or query.query)
        if not names:
            raise DiscoveryError(f"Overture has no category for {(query.category or query.query)!r}")
        self.open_city(query.city, query.country)
        rows = self.reader.search(names, self._city_names, query.limit)
        return [b for b in (map_place(r, query) for r in rows) if b is not None]
