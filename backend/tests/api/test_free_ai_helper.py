"""The free AI helper: every claimed site's chat, a monthly allowance, and the emails that tell the owner."""

import re
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.agents import registry
from app.cli import cmd_enable_free_chat
from app.domains.billing.entitlements import Feature, has_feature
from app.domains.billing.enums import PlanCode
from app.domains.billing.plans import FREE_CHAT_MONTHLY_CONVERSATIONS, PLAN_CATALOG
from app.models import Business, ChatbotSettings, ChatConversation, Plan
from app.services.chat_notifications import ChatNotifier
from app.services.chatbot_service import ChatbotService, over_allowance_reply
from app.services.providers import providers


def _claim(client, published_site, email="santos.plumbing@gmail.com") -> dict[str, str]:
    subdomain = published_site["website"]["subdomain"]
    client.post("/api/v1/claims", json={"subdomain": subdomain, "claimant_name": "Jose", "claimant_email": email})
    token = re.search(r"token=([\w-]+)", providers.email.outbox[-1].text).group(1)
    tokens = client.post("/api/v1/claims/verify", json={"token": token, "password": "OwnerPass!2026"}).json()
    return {"Authorization": f"Bearer {tokens['tokens']['access_token']}"}


@pytest.fixture
def owner(client, published_site):
    return _claim(client, published_site)


@pytest.fixture
def sub(published_site) -> str:
    return published_site["website"]["subdomain"]


def _allowance(db, conversations: int | None) -> None:
    plan = db.get(Plan, PlanCode.FREE)
    plan.features = {**plan.features, "ai_chat_monthly_conversations": conversations}
    db.commit()


def _chat(client, sub: str, message: str, token: str | None = None) -> dict:
    body = {"message": message, **({"session_token": token} if token else {})}
    response = client.post(f"/api/v1/public/sites/{sub}/chat", json=body)
    assert response.status_code == 200, response.text
    return response.json()


def _turn_on(client, owner) -> None:
    assert client.put("/api/v1/customer/chatbot/settings", headers=owner, json={"enabled": True}).status_code == 200


def _mails(subject_part: str) -> list:
    return [m for m in providers.email.outbox if subject_part in m.subject]


def _business_id(db):
    return db.scalar(select(Business.id))


# --- What public pages may promise -------------------------------------------------------------------
def test_public_pages_learn_whether_a_free_site_gets_the_assistant(client, settings, monkeypatch):
    assert client.get("/api/v1/public/features").json() == {"free_ai_helper": False}  # off until it is ready
    monkeypatch.setattr(settings, "free_ai_helper_enabled", True)
    assert client.get("/api/v1/public/features").json() == {"free_ai_helper": True}


# --- The plans -------------------------------------------------------------------------------------
def test_free_and_professional_get_a_limited_assistant_and_business_gets_it_unlimited():
    features = {p["code"].value: p["features"] for p in PLAN_CATALOG}
    for plan in ("free", "professional"):
        assert has_feature(features[plan], Feature.AI_CHATBOT)
        assert features[plan]["ai_chat_monthly_conversations"] == FREE_CHAT_MONTHLY_CONVERSATIONS
    assert has_feature(features["business"], Feature.AI_CHATBOT)
    assert features["business"]["ai_chat_monthly_conversations"] is None
    assert not has_feature(features["free"], Feature.CRM)  # the free helper doesn't hand out the rest of Business


# --- Answering and the allowance ---------------------------------------------------------------------
def test_a_free_owner_can_turn_the_assistant_on_and_visitors_get_answers(client, owner, sub, sites_dir):
    _turn_on(client, owner)
    assert 'class="chat__toggle' in (sites_dir / sub / "index.html").read_text(encoding="utf-8")
    first = _chat(client, sub, "Hello")
    assert first["reply"] and not first["reply"].startswith("Thanks for your message")
    usage = client.get("/api/v1/customer/chatbot/usage", headers=owner).json()
    assert usage["answered"] == 1 and usage["missed"] == 0 and usage["limit"] == FREE_CHAT_MONTHLY_CONVERSATIONS
    assert usage["remaining"] == FREE_CHAT_MONTHLY_CONVERSATIONS - 1


def test_after_the_allowance_visitors_only_get_to_leave_their_details(client, owner, sub, db, monkeypatch):
    _allowance(db, 2)
    _turn_on(client, owner)
    sessions = [_chat(client, sub, "Hello")["session_token"] for _ in range(2)]
    assert _chat(client, sub, "Hello", sessions[0])["reply"]  # a conversation already under way keeps going

    def no_model(*_a, **_k):
        raise AssertionError("past the allowance the assistant must not answer")

    monkeypatch.setattr(registry, "get_chat_agent", no_model)
    over = _chat(client, sub, "What time do you open?")
    assert over["reply"] == over_allowance_reply("Santos Plumbing Services")
    leave = _chat(client, sub, "My name is Lito Cruz, call me at 0917 222 3333", over["session_token"])
    assert "passed your details" in leave["reply"]

    usage = client.get("/api/v1/customer/chatbot/usage", headers=owner).json()
    assert (usage["answered"], usage["missed"], usage["remaining"]) == (2, 1, 0)
    db.expire_all()
    conversation = db.scalars(select(ChatConversation).where(ChatConversation.over_allowance.is_(True))).one()
    assert conversation.lead_captured


def test_the_allowance_starts_again_next_month(client, owner, sub, db, settings):
    _allowance(db, 1)
    _turn_on(client, owner)
    _chat(client, sub, "Hello")
    service = ChatbotService(db, settings)
    now = datetime.now(UTC)
    this_month = service.usage(_business_id(db), now)
    next_month = service.usage(_business_id(db), (now.replace(day=1) + timedelta(days=32)).replace(day=2))
    assert this_month.answered == 1 and this_month.remaining == 0
    assert next_month.answered == 0 and next_month.remaining == 1


def test_business_has_no_allowance(client, owner, sub, db, monkeypatch):
    _allowance(db, 1)
    assert client.post("/api/v1/customer/subscription", headers=owner, json={"plan": "business"}).status_code == 200
    _turn_on(client, owner)
    for _ in range(3):
        assert not _chat(client, sub, "Hello")["reply"].startswith("Thanks for your message")
    usage = client.get("/api/v1/customer/chatbot/usage", headers=owner).json()
    assert usage["limit"] is None and usage["remaining"] is None and usage["answered"] == 3


# --- Telling the owner -----------------------------------------------------------------------------------
def test_the_owner_hears_about_the_first_answer_once(client, owner, sub):
    _turn_on(client, owner)
    client.post("/api/v1/customer/chatbot/knowledge", headers=owner,
                json={"title": "Do you work on Sundays?", "content": "We do emergency visits on Sundays."})
    session = _chat(client, sub, "Hello")["session_token"]
    assert not _mails("answered a customer's question")  # a greeting isn't an answer
    answer = _chat(client, sub, "Do you work on Sundays?", session)
    assert "emergency visits on Sundays" in answer["reply"]
    mails = _mails("answered a customer's question")
    assert len(mails) == 1 and mails[0].to == "santos.plumbing@gmail.com"
    assert "Do you work on Sundays?" in mails[0].text and "/portal/assistant" in mails[0].text
    _chat(client, sub, "Do you work on Sundays?", session)
    assert len(_mails("answered a customer's question")) == 1


def test_a_visitor_leaving_details_is_emailed_to_a_free_owner_but_not_to_automation_plans(client, owner, sub):
    _turn_on(client, owner)
    session = _chat(client, sub, "Hello")["session_token"]
    _chat(client, sub, "My name is Lito Cruz, call me at 0917 222 3333", session)
    mails = _mails("left their details")
    assert len(mails) == 1 and "Lito Cruz" in mails[0].text and "0917 222 3333" in mails[0].text
    assert "under Customer Assistant" in mails[0].text and "customer list" not in mails[0].text  # not on this plan
    assert client.post("/api/v1/customer/subscription", headers=owner, json={"plan": "business"}).status_code == 200
    other = _chat(client, sub, "Hello")["session_token"]
    _chat(client, sub, "I'm Ana Reyes, ana@example.com", other)
    assert len(_mails("left their details")) == 1  # Business owners get this from their automations


def test_the_owner_hears_once_a_month_that_the_allowance_ran_out(client, owner, sub, db):
    _allowance(db, 1)
    _turn_on(client, owner)
    _chat(client, sub, "Hello")
    assert not _mails("free conversations")
    _chat(client, sub, "Hello")
    _chat(client, sub, "Hello")
    assert len(_mails("used this month's 1 free conversations")) == 1


def test_the_owner_can_switch_the_emails_off(client, owner, sub):
    assert client.put("/api/v1/customer/chatbot/settings", headers=owner,
                      json={"enabled": True, "notify_owner": False}).json()["notify_owner"] is False
    session = _chat(client, sub, "Hello")["session_token"]
    _chat(client, sub, "My name is Lito Cruz, call me at 0917 222 3333", session)
    assert not _mails("left their details") and not _mails("answered a customer's question")


def test_the_weekly_summary_goes_out_once_a_week_and_only_when_there_was_something(client, owner, sub, db, settings):
    _turn_on(client, owner)
    now = datetime.now(UTC)
    assert ChatNotifier(db, settings).weekly(now + timedelta(days=8)) == {"sent": 0, "skipped": 1}  # nothing to report
    _chat(client, sub, "Hello")
    notifier = ChatNotifier(db, settings)
    assert notifier.weekly(now + timedelta(days=2)) == {"sent": 0, "skipped": 1}  # too soon
    assert notifier.weekly(now + timedelta(days=8)) == {"sent": 1, "skipped": 0}
    db.commit()
    mail = _mails("this week")[0]
    assert "1 conversation" in mail.text and f"of {FREE_CHAT_MONTHLY_CONVERSATIONS} free conversations" in mail.text
    assert ChatNotifier(db, settings).weekly(now + timedelta(days=9)) == {"sent": 0, "skipped": 1}


# --- Switching it on ---------------------------------------------------------------------------------------
def test_the_assistant_stays_off_at_claim_until_the_helper_is_switched_on(client, published_site):
    owner = _claim(client, published_site)
    assert client.get("/api/v1/customer/chatbot/settings", headers=owner).json()["enabled"] is False


def test_a_claimed_site_gets_the_assistant_straight_away(client, published_site, sub, settings, monkeypatch, sites_dir):
    monkeypatch.setattr(settings, "free_ai_helper_enabled", True)
    owner = _claim(client, published_site)
    assert client.get("/api/v1/customer/chatbot/settings", headers=owner).json()["enabled"] is True
    assert 'class="chat__toggle' in (sites_dir / sub / "index.html").read_text(encoding="utf-8")
    assert _chat(client, sub, "Hello")["reply"]
    assert client.get("/api/v1/customer/chatbot/knowledge", headers=owner).json()  # built from the site, not empty


def test_sites_claimed_earlier_can_be_switched_on_but_an_owners_choice_is_kept(
        client, published_site, sub, db, settings, monkeypatch, sites_dir):
    owner = _claim(client, published_site)
    assert cmd_enable_free_chat(db, settings, 10)["error"] == 1  # refuses while the helper is switched off
    monkeypatch.setattr(settings, "free_ai_helper_enabled", True)
    assert cmd_enable_free_chat(db, settings, 10) == {"enabled": 1, "skipped": 0}
    assert client.get("/api/v1/customer/chatbot/settings", headers=owner).json()["enabled"] is True
    assert 'class="chat__toggle' in (sites_dir / sub / "index.html").read_text(encoding="utf-8")

    client.put("/api/v1/customer/chatbot/settings", headers=owner, json={"enabled": False})
    assert cmd_enable_free_chat(db, settings, 10) == {"enabled": 0, "skipped": 1}  # they turned it off: leave it
    db.expire_all()
    assert db.scalar(select(ChatbotSettings.enabled)) is False
