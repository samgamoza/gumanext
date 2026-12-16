"""Onboarding funnel A7c: the claim assistant beside the private draft."""

from __future__ import annotations

import re

from sqlalchemy import select

from app.domains.sales import ActivitySource
from app.models import ChatConversation, ProspectActivity, ProspectTask, Website
from app.services.chatbot_service import ChatbotService
from app.services.prospect_service import ProspectService
from app.services.providers import providers
from tests.api import test_claim_links as links
from tests.api.test_claim_links import OWNER_EMAIL, START, emailed_token

draft = links.draft  # the claim-link fixtures (A7a), shared
engine_settings = links.engine_settings


def ask(client, token, message="", session=None, person=False):
    response = client.post(f"{START}/{token}/assistant",
                           json={"message": message, "session_token": session, "request_person": person})
    assert response.status_code == 200, response.text
    return response.json()


def activities(db, business_id) -> list[ProspectActivity]:
    prospect = ProspectService(db).for_business(business_id)
    return list(db.scalars(select(ProspectActivity).where(ProspectActivity.prospect_id == prospect.id)))


def test_the_assistant_answers_from_platform_facts_and_says_it_is_an_ai(client, draft, engine_settings, db):
    token = emailed_token(db, engine_settings)
    hello = ask(client, token, "Hi")
    assert hello["strategy"] == "greeting" and "an AI" in hello["reply"] and hello["ai"] is True

    free = ask(client, token, "Is it really free? What's the catch?", hello["session_token"])
    assert free["session_token"] == hello["session_token"]
    assert free["strategy"] == "retrieval" and "free" in free["reply"].lower()
    assert ask(client, token, "Libre ba ito?")["reply"].startswith("Claiming your website is free")
    assert "upload your own photos" in ask(client, token, "Can I change the photos?")["reply"]

    chats = [a for a in activities(db, draft["business_id"]) if a.type.value == "assistant_chat"]
    assert len(chats) == 3  # one per conversation (three sessions above), from its first question
    assert {a.source for a in chats} == {ActivitySource.AI}
    assert ProspectService(db).for_business(draft["business_id"]).stage.value in ("engaged", "conversation")


def test_prices_come_from_the_plan_catalogue(client, draft, engine_settings, db):
    token = emailed_token(db, engine_settings)
    reply = ask(client, token, "How much is the Professional plan?")["reply"]
    assert "₱499 per month" in reply


def test_an_unanswerable_question_hands_off_honestly_without_guessing(client, draft, engine_settings, db):
    token = emailed_token(db, engine_settings)
    answer = ask(client, token, "Do you also repair refrigerators near Clark airport?")
    assert answer["strategy"] == "handoff" and "Talk to a person" in answer["reply"]
    assert answer["handed_off"] is False
    assert db.scalar(select(ProspectTask)) is None  # only an explicit request reaches the team


def test_asking_for_a_person_creates_one_task_for_the_team(client, draft, engine_settings, db):
    token = emailed_token(db, engine_settings)
    first = ask(client, token, "Pwede ko bang makausap ng tao? My number is 0917 555 0199")
    assert first["strategy"] == "person" and first["handed_off"] is True
    again = ask(client, token, session=first["session_token"], person=True)  # the button, same conversation
    assert again["handed_off"] is True and "already" in again["reply"]

    tasks = db.scalars(select(ProspectTask)).all()
    assert len(tasks) == 1 and "Reyes Bakery asked for a person" in tasks[0].title
    handoff = next(a for a in activities(db, draft["business_id"]) if a.type.value == "handoff_requested")
    assert handoff.source is ActivitySource.AI
    assert handoff.data["task_id"] == str(tasks[0].id) and handoff.data["contact_left"]["phone"]
    assert ProspectService(db).for_business(draft["business_id"]).stage.value == "conversation"


def test_claim_conversations_stay_out_of_the_owners_chat_inbox(client, draft, engine_settings, db, settings):
    token = emailed_token(db, engine_settings)
    reply = ask(client, token, "Who are you?")
    assert db.scalar(select(ChatConversation)).channel == "claim"
    assert ChatbotService(db, settings).conversations(draft["business_id"]) == []
    # A claim-assistant session can't be reused on the published site's chat.
    assert client.post(f"/api/v1/public/sites/{draft['subdomain']}/chat",
                       json={"message": "hi", "session_token": reply["session_token"]}).status_code == 404


def test_the_assistant_closes_once_the_site_is_claimed(client, draft, engine_settings, db):
    token = emailed_token(db, engine_settings)
    client.post(f"{START}/{token}/claim", json={"claimant_name": "Ana Reyes", "claimant_email": OWNER_EMAIL})
    verify = re.search(r"token=([\w-]+)", providers.email.outbox[-1].text).group(1)
    client.post("/api/v1/claims/verify", json={"token": verify, "password": "OwnerPass!2026"})
    db.expire_all()
    assert db.get(Website, draft["website_id"]).is_claimed
    closed = client.post(f"{START}/{token}/assistant", json={"message": "Is it free?"})
    assert closed.status_code == 404


def test_an_empty_message_is_rejected(client, draft, engine_settings, db):
    token = emailed_token(db, engine_settings)
    assert client.post(f"{START}/{token}/assistant", json={"message": "  "}).status_code == 422
