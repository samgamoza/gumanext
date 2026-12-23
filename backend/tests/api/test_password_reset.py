"""Forgotten passwords: a one-time link by email, or by text for an owner who signs in with a mobile number."""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.core.security import hash_password
from app.domains.customers.enums import UserRole
from app.models import PasswordReset, User
from app.services.providers import providers

AUTH = "/api/v1/auth"
OLD, NEW = "Password!2026", "A-new-password-2027"


@pytest.fixture
def owner(client, db) -> User:
    user = User(email="owner@bakery.ph", password_hash=hash_password(OLD), role=UserRole.CUSTOMER)
    db.add(user)
    db.commit()
    return user


def ask(client, who: str):
    return client.post(f"{AUTH}/forgot-password", json={"email": who})


def emailed_token() -> str:
    return re.search(r"/reset-password\?token=([\w-]+)", providers.email.outbox[-1].text).group(1)


def sign_in(client, who: str, password: str) -> int:
    return client.post(f"{AUTH}/login", json={"email": who, "password": password}).status_code


def test_an_owner_chooses_a_new_password_from_an_emailed_link(client, owner):
    assert ask(client, " Owner@Bakery.ph ").status_code == 200
    assert providers.email.outbox[-1].to == "owner@bakery.ph"
    done = client.post(f"{AUTH}/reset-password", json={"token": emailed_token(), "new_password": NEW})
    assert done.status_code == 200, done.text
    headers = {"Authorization": f"Bearer {done.json()['access_token']}"}
    assert client.get(f"{AUTH}/me", headers=headers).json()["email"] == "owner@bakery.ph"  # signed in at once
    assert (sign_in(client, "owner@bakery.ph", OLD), sign_in(client, "owner@bakery.ph", NEW)) == (401, 200)
    assert "was changed" in providers.email.outbox[-1].subject  # and told, in case it wasn't them


def test_an_owner_without_an_email_gets_the_link_by_text(client, db):
    db.add(User(email=None, phone="639175550199", password_hash=hash_password(OLD), role=UserRole.CUSTOMER))
    db.commit()
    assert ask(client, "0917 555 0199").status_code == 200
    phone, text = providers.sms.outbox[-1]
    token = re.search(r"token=([\w-]+)", text).group(1)
    assert phone == "639175550199"
    assert client.post(f"{AUTH}/reset-password", json={"token": token, "new_password": NEW}).status_code == 200
    assert sign_in(client, "0917 555 0199", NEW) == 200


def test_the_answer_does_not_say_who_has_an_account(client, owner):
    known, unknown = ask(client, "owner@bakery.ph"), ask(client, "nobody@bakery.ph")
    assert (known.status_code, known.json()) == (unknown.status_code, unknown.json())
    assert len(providers.email.outbox) == 1


def test_a_deactivated_account_gets_no_link(client, owner, db):
    owner.is_active = False
    db.commit()
    assert ask(client, "owner@bakery.ph").status_code == 200 and not providers.email.outbox


def test_a_link_works_once_and_retires_the_others(client, owner):
    ask(client, "owner@bakery.ph")
    first = emailed_token()
    ask(client, "owner@bakery.ph")
    second = emailed_token()
    assert client.post(f"{AUTH}/reset-password", json={"token": second, "new_password": NEW}).status_code == 200
    for used in (first, second):
        refused = client.post(f"{AUTH}/reset-password", json={"token": used, "new_password": "Another-one-2027"})
        assert refused.status_code == 422 and refused.json()["error"] == "reset_link_invalid"
    assert sign_in(client, "owner@bakery.ph", NEW) == 200


def test_a_link_expires_and_is_stored_only_as_a_hash(client, owner, db):
    ask(client, "owner@bakery.ph")
    token = emailed_token()
    row = db.scalar(select(PasswordReset))
    assert row.token_hash != token
    row.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    db.commit()
    refused = client.post(f"{AUTH}/reset-password", json={"token": token, "new_password": NEW})
    assert refused.status_code == 422 and sign_in(client, "owner@bakery.ph", OLD) == 200


def test_sessions_from_before_the_reset_are_signed_out(client, owner, db):
    before = client.post(f"{AUTH}/login", json={"email": "owner@bakery.ph", "password": OLD}).json()
    headers = {"Authorization": f"Bearer {before['access_token']}"}
    assert client.get(f"{AUTH}/me", headers=headers).status_code == 200
    ask(client, "owner@bakery.ph")
    client.post(f"{AUTH}/reset-password", json={"token": emailed_token(), "new_password": NEW})
    db.refresh(owner)
    owner.sessions_valid_from = owner.sessions_valid_from + timedelta(seconds=2)  # tokens count in whole seconds
    db.commit()
    assert client.get(f"{AUTH}/me", headers=headers).status_code == 401
    assert client.post(f"{AUTH}/refresh", json={"refresh_token": before["refresh_token"]}).status_code == 401


def test_asking_is_limited_and_a_failed_send_stays_quiet(client, owner, monkeypatch):
    def broken(message) -> None:
        raise OSError("mail server down")

    monkeypatch.setattr(providers.email, "send", broken)
    assert [ask(client, "owner@bakery.ph").status_code for _ in range(4)] == [200, 200, 200, 429]


def test_a_short_password_is_refused(client, owner):
    ask(client, "owner@bakery.ph")
    assert client.post(f"{AUTH}/reset-password", json={"token": emailed_token(), "new_password": "short"}
                       ).status_code == 422
