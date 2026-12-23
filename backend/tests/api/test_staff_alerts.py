"""Staff hear at once when a claim waits for them: the owner can do nothing until somebody decides."""

from __future__ import annotations

import re

import pytest

from app.services.providers import providers


def claim(client, sub: str, email: str) -> dict:
    client.post("/api/v1/claims", json={"subdomain": sub, "claimant_name": "Maria Cruz", "claimant_email": email})
    token = re.search(r"token=([\w-]+)", providers.email.outbox[-1].text).group(1)
    return client.post("/api/v1/claims/verify", json={"token": token, "password": "OwnerPass!2026"}).json()


def alerts() -> list:
    return [m for m in providers.email.outbox if m.subject.startswith("Claim to check")]


@pytest.fixture
def sub(published_site) -> str:
    return published_site["website"]["subdomain"]


def test_admins_and_operators_are_emailed(client, sub, operator_headers, readonly_headers):
    assert claim(client, sub, "maria@gmail.com")["status"] == "manual_review"
    assert [m.to for m in alerts()] == ["admin@test.io", "operator@test.io"]  # not the read-only account
    text = alerts()[0].text
    assert "Maria Cruz" in text and "Santos Plumbing Services" in text and "/admin/claims" in text


def test_a_claim_that_needs_nobody_alerts_nobody(client, sub):
    assert claim(client, sub, "santos.plumbing@gmail.com")["status"] == "approved"
    assert alerts() == []


def test_the_alerts_can_go_to_a_chosen_address(client, sub, settings, monkeypatch):
    monkeypatch.setattr(settings, "staff_alert_emails", "claims@team.ph, boss@team.ph")
    claim(client, sub, "maria@gmail.com")
    assert [m.to for m in alerts()] == ["claims@team.ph", "boss@team.ph"]


def test_a_failed_alert_does_not_lose_the_claim_or_the_other_alerts(client, sub, operator_headers, monkeypatch):
    send = providers.email.send

    def flaky(message) -> None:
        if message.to == "admin@test.io":
            raise OSError("mailbox full")
        send(message)

    monkeypatch.setattr(providers.email, "send", flaky)
    assert claim(client, sub, "maria@gmail.com")["status"] == "manual_review"
    assert [m.to for m in alerts()] == ["operator@test.io"]
