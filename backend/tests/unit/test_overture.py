"""Overture Maps discovery. No network: HTTP is mocked and DuckDB reads a small local file laid out like Overture's."""

from __future__ import annotations

import duckdb
import httpx
import pytest

from app.domains.business_discovery.providers import overture
from app.domains.business_discovery.providers.base import DiscoveryError, DiscoveryQuery, DiscoveryQuotaExceeded
from app.domains.business_discovery.providers.overture import DuckDbPlacesReader, OvertureDiscoveryProvider, map_place
from app.domains.taxonomy.overture_categories import OVERTURE_CATEGORIES, overture_names_for
from app.domains.taxonomy.seed import load_seed

RELEASE = "2026-12-16.0"
BERGEN = [{"name": "Bergen", "boundingbox": ["60.17", "60.53", "5.14", "5.68"]}]


@pytest.fixture
def reader(tmp_path, monkeypatch) -> DuckDbPlacesReader:
    """The real reader over a local file with Overture's column layout."""
    folder = tmp_path / RELEASE / "theme=places" / "type=place"
    folder.mkdir(parents=True)
    con = duckdb.connect()
    con.execute("""CREATE TABLE places (id VARCHAR, names STRUCT("primary" VARCHAR), confidence DOUBLE,
        websites VARCHAR[], emails VARCHAR[], socials VARCHAR[], phones VARCHAR[],
        addresses STRUCT(freeform VARCHAR, locality VARCHAR, postcode VARCHAR, region VARCHAR, country VARCHAR)[],
        sources STRUCT(property VARCHAR, dataset VARCHAR, license VARCHAR)[], operating_status VARCHAR,
        taxonomy STRUCT("primary" VARCHAR, hierarchy VARCHAR[], alternates VARCHAR[]),
        bbox STRUCT(xmin DOUBLE, ymin DOUBLE, xmax DOUBLE, ymax DOUBLE))""")

    def add(id_, name, *, phone="+4755123456", confidence=0.9, status="open", city="Bergen", country="NO", x=5.3,
            kind="bakery", hierarchy=("food_and_drink", "casual_eatery", "bakery"), licenses=("CDLA-Permissive-2.0",),
            website=None):
        con.execute("INSERT INTO places SELECT ?, {'primary': ?}, ?, ?, NULL, NULL, ?, "
                    "[{'freeform': 'Gate 1', 'locality': ?, 'postcode': '5003', 'region': NULL, 'country': ?}], "
                    "list_transform(?::VARCHAR[], lambda l: {'property': '', 'dataset': 'd', 'license': l}), ?, "
                    "{'primary': ?, 'hierarchy': ?::VARCHAR[], 'alternates': NULL}, "
                    "{'xmin': ?, 'ymin': 60.3, 'xmax': ?, 'ymax': 60.3}",
                    [id_, name, confidence, [website] if website else None,
                     [phone] if phone else None, city, country, list(licenses), status, kind,
                     list(hierarchy), x, x])

    add("no-phone", "Ingen Telefon", phone=None, confidence=0.99)
    add("best", "Godt Brød", licenses=("CDLA-Permissive-2.0", "Apache-2.0", "Apache-2.0"))
    add("has-site", "Kjent Bakeri", confidence=1.0, website="https://kjent.no")
    add("neighbour", "Nabo Bakeri", city="Askøy", confidence=1.0)
    add("closed", "Stengt Bakeri", status="permanently_closed")
    add("doubtful", "Kanskje Bakeri", confidence=0.2)
    add("abroad", "Bagare", country="SE")
    add("elsewhere", "Oslo Bakeri", x=10.7)
    add("dentist", "Tannlege", kind="dental_clinic", hierarchy=("health_care", "dental_clinic"))
    con.execute(f"COPY places TO '{(folder / 'part-0.parquet').as_posix()}' (FORMAT parquet)")
    monkeypatch.setattr(overture, "BUCKET", tmp_path.as_posix())
    r = DuckDbPlacesReader()
    r._con = duckdb.connect()  # no httpfs: nothing to fetch
    return r


def provider(reader, outline=BERGEN, catalog=None, status=200) -> tuple[OvertureDiscoveryProvider, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if "nominatim" in request.url.host:
            return httpx.Response(status, json=outline)
        return httpx.Response(200, json=catalog if catalog is not None else {"latest": RELEASE})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    return OvertureDiscoveryProvider(client, user_agent="GumaNextTest/1", reader_factory=lambda: reader), seen


def bakery(**kw) -> DiscoveryQuery:
    return DiscoveryQuery(**{"category": "bakery", "city": "Bergen", "country": "NO"} | kw)


def test_a_city_is_read_and_ranked(reader):
    p, _ = provider(reader)
    found = p.discover(bakery())
    # Closed, doubtful, foreign and out-of-town places are left out. The named city comes before its neighbours,
    # businesses that can be phoned before those that can't, and those without a website before those with one.
    assert [b.place_id for b in found] == ["overture:best", "overture:has-site", "overture:no-phone",
                                          "overture:neighbour"]
    best = found[0]
    assert (best.name, best.phone, best.city, best.country) == ("Godt Brød", "+4755123456", "Bergen", "NO")
    assert best.license == "Apache-2.0, CDLA-Permissive-2.0"  # this record's own, each once
    assert [b.place_id for b in p.discover(bakery(limit=1))] == ["overture:best"]


def test_a_city_is_read_once_for_all_its_categories(reader, monkeypatch):
    p, seen = provider(reader)
    loads = []
    load = reader.load
    monkeypatch.setattr(reader, "load", lambda *a: (loads.append(a), load(*a)))
    assert p.discover(bakery())
    assert [b.name for b in p.discover(bakery(category="dental clinic"))] == ["Tannlege"]
    assert len(loads) == 1 and len(seen) == 3  # one outline, the release, and its files
    assert all(r.headers["user-agent"] == "GumaNextTest/1" for r in seen)
    p.discover(bakery(city="Askøy"))
    assert len(loads) == 2 and len(seen) == 5  # a new city; the release is already known


@pytest.mark.parametrize(("kwargs", "error"), [
    ({"outline": []}, "no city called"),
    ({"outline": [{"name": "Vestland", "boundingbox": ["58", "62", "4", "8"]}]}, "too large"),
    ({"outline": [{"name": "Bergen"}]}, "no outline"),
    ({"catalog": {"latest": "../../evil"}}, "no current release"),
    ({"status": 500}, "City lookup error 500"),
])
def test_lookups_that_fail_say_why(reader, kwargs, error):
    p, _ = provider(reader, **kwargs)
    with pytest.raises(DiscoveryError, match=error):
        p.discover(bakery())


def test_limits_are_reported_as_quota(reader):
    p, _ = provider(reader, status=429)
    with pytest.raises(DiscoveryQuotaExceeded):
        p.discover(bakery())


def test_a_release_that_is_gone_is_a_discovery_error(reader):
    p, _ = provider(reader, catalog={"latest": "2020-01-01.0"})
    with pytest.raises(DiscoveryError, match="Overture read failed"):
        p.discover(bakery())


def test_unusable_details_do_not_lose_the_business():
    place = {"id": "x", "name": "Bakkerij", "email": "not an address", "phone": "1" * 40, "website": "h" * 501,
             "address": {"locality": "ANTWERPEN"}, "socials": ["https://facebook.com/bakkerij"], "licenses": [None]}
    b = map_place(place, bakery(country="BE"))
    assert b is not None and (b.email, b.phone, b.website, b.license) == (None, None, None, None)
    assert b.city == "Antwerpen" and b.facebook == "https://facebook.com/bakkerij"
    assert map_place({**place, "name": " "}, bakery()) is None


def test_every_business_type_is_mapped():
    nodes = load_seed().nodes
    groups = {n.parent_key for n in nodes if n.parent_key}
    assert set(OVERTURE_CATEGORIES) == {n.key for n in nodes} - groups - {"other_business"}


def test_categories_become_overture_names():
    assert overture_names_for("dental clinic") == ["dental_clinic"]
    assert overture_names_for("tapas_bar") == ["tapas_bar"]  # Overture's own name, used as it is
    assert {"dental_clinic", "physical_therapy"} <= set(overture_names_for("Health and Medical"))
    assert overture_names_for("zzzz") == [] == overture_names_for(None)


# --- Reading only the files that cover the city ---------------------------------------------------------
NEAR, FAR = [4.0, 60.0, 6.0, 61.0], [100.0, -10.0, 110.0, 0.0]


def catalog_provider(reader, monkeypatch, boxes=(FAR, NEAR), said=(FAR, NEAR), name="part-00001-ab-c000.zstd.parquet"):
    """A provider whose catalog lists two files; returns it with the files each load was given."""
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if "nominatim" in request.url.host:
            return httpx.Response(200, json=BERGEN)
        if path.endswith("collection.json"):
            return httpx.Response(200, json={
                "extent": {"spatial": {"bbox": [[-180, -90, 180, 90], *boxes]}},
                "links": [{"rel": "root", "href": "x"}, {"rel": "item", "href": "./0/0.json"},
                          {"rel": "item", "href": "./1/1.json"}]})
        if path.endswith(("/0.json", "/1.json")):
            return httpx.Response(200, json={"bbox": said[int(path[-6])],
                                             "assets": {"aws": {"href": f"https://bucket/x/{name}"}}})
        return httpx.Response(200, json={"latest": RELEASE})

    given = []
    monkeypatch.setattr(reader, "load", lambda *a: given.append(a[3]))
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return OvertureDiscoveryProvider(client, user_agent="t", reader_factory=lambda: reader), given


def test_only_the_file_covering_the_city_is_read(reader, monkeypatch):
    p, given = catalog_provider(reader, monkeypatch)
    p.open_city("Bergen", "NO")
    assert given == [["part-00001-ab-c000.zstd.parquet"]]


@pytest.mark.parametrize("odd", [
    {"said": (NEAR, FAR)},  # the lists aren't in the same order
    {"boxes": (NEAR,)},  # or not the same length
    {"name": "x') UNION SELECT 1 --"},
])
def test_an_unexpected_catalog_means_every_file_is_read(reader, monkeypatch, odd):
    p, given = catalog_provider(reader, monkeypatch, **odd)
    p.open_city("Bergen", "NO")
    assert given == [[]]


def test_a_named_file_is_the_one_read(reader, tmp_path):
    folder = tmp_path / RELEASE / "theme=places" / "type=place"
    (folder / "part-0.parquet").rename(folder / "part-00001-ab-c000.zstd.parquet")
    (folder / "part-00002-cd-c000.zstd.parquet").write_bytes(b"never opened")
    reader.load(RELEASE, (5.14, 60.17, 5.68, 60.53), "NO", ["part-00001-ab-c000.zstd.parquet"])
    assert reader.coverage()["places"] == 5
