"""The vendor check end to end, with Overture stood in for. Nothing about the sample is stored."""

from __future__ import annotations

import pytest
from sqlalchemy import func, select

from app.domains.business_discovery.providers.base import DiscoveryError
from app.models import AuditLog, Business
from app.services import vendor_check_service

URL = "/api/v1/discovery/vendor-check"
CSV = ("Company Name,City,State,Phone,Email\nKnown Bakery,Springfield,IL,(217) 314-9435,hi@known.com\n"
       "New Bakery LLC,Springfield,IL,(217) 555-0142,\nLost Bakery,Nowhere,IL,(217) 555-0143,\n")


class Source:
    def __init__(self, *_):
        pass

    def open_city(self, city, country):
        if city.startswith("Nowhere"):
            raise DiscoveryError("no city called 'Nowhere, Illinois' was found in US")

    def lookalikes(self, phones, sites, words):
        return [{"name": "Known Bakery", "phone": "+12173149435", "email": None, "address": {}}]

    def coverage(self):
        return {"places": 9946, "phones": 8732, "emails": 2597}


@pytest.fixture(autouse=True)
def _overture(monkeypatch):
    monkeypatch.setattr(vendor_check_service, "source_for", lambda *_: Source())


def upload(client, headers, data=CSV, country="US"):
    return client.post(f"{URL}/sample", files={"file": ("sample.csv", data, "text/csv")}, data={"country": country},
                       headers=headers)


def test_from_file_to_verdict(client, db, operator_headers):
    before = (db.scalar(select(func.count(Business.id))), db.scalar(select(func.count(AuditLog.id))))
    sample = upload(client, operator_headers).json()
    assert sample["cities"] == [{"city": "Springfield, Illinois", "rows": 2}, {"city": "Nowhere, Illinois", "rows": 1}]
    results = []
    for group in sample["cities"]:
        rows = [r for r in sample["rows"] if r["place"] == group["city"]]
        got = client.post(f"{URL}/city", json={"country": "US", "city": group["city"], "rows": rows},
                          headers=operator_headers)
        assert got.status_code == 200, got.text
        results += got.json()["results"]
    assert [(r["name"], r["status"], r["phone"], r["email"], r["adds"]) for r in results] == [
        ("Known Bakery", "found", "same", "vendor_only", True),
        ("New Bakery LLC", "new", "vendor_only", "neither", True),
        ("Lost Bakery", "unchecked", None, None, False)]
    assert "Nowhere" in results[2]["reason"]
    total = client.post(f"{URL}/summary", json={"results": results, "price_per_record": 0.39}, headers=operator_headers)
    assert total.json() | {"score_low": 0, "score_high": 0} == total.json() | {
        "score": 100, "checked": 2, "unchecked": 1, "verdict": "too_small", "cost_per_added": 0.39,
        "score_low": 0, "score_high": 0}
    assert (db.scalar(select(func.count(Business.id))), db.scalar(select(func.count(AuditLog.id)))) == before


def test_bad_files_and_countries_are_explained(client, operator_headers):
    assert "Excel" in upload(client, operator_headers, b"PK\x03\x04xx").text
    assert upload(client, operator_headers, country="XX").status_code == 422
    assert upload(client, operator_headers, b"Name,City\n" + b"x" * (2 * 1024 * 1024)).status_code == 422


def test_only_staff_who_can_edit_may_use_it(client, readonly_headers):
    assert upload(client, readonly_headers).status_code == 403
    assert upload(client, {}).status_code == 401


def test_a_second_check_waits_its_turn(client, operator_headers, monkeypatch):
    monkeypatch.setattr(vendor_check_service, "WAIT_FOR_TURN_SECONDS", 0.01)
    body = {"country": "US", "city": "Springfield, Illinois", "rows": [{"line": 2, "name": "Known Bakery"}]}
    with vendor_check_service._turn:
        assert client.post(f"{URL}/city", json=body, headers=operator_headers).status_code == 409
    assert client.post(f"{URL}/city", json=body, headers=operator_headers).status_code == 200
