"""GumaChat on the home page: answers from our own facts, and passes a visitor to the team when they ask."""

from __future__ import annotations

import json

import pytest
from sqlalchemy import func, select

from app.agents import registry
from app.agents.chat_agent import ChatAgent
from app.models import ChatConversation
from app.services.providers import providers
from tests.fakes import FakeLLM


@pytest.fixture
def team(settings, monkeypatch) -> None:
    monkeypatch.setattr(settings, "staff_alert_emails", "team@test.io")


def ask(client, message="", history=(), **extra) -> dict:
    response = client.post("/api/v1/public/gumachat", json={
        "message": message, "history": [{"role": r, "text": t} for r, t in history], **extra})
    assert response.status_code == 200, response.text
    return response.json()


def alerts() -> list:
    return [m for m in providers.email.outbox if m.subject == "A visitor wants to talk to a person"]


def test_it_answers_in_the_visitors_language_and_offers_the_next_step(client):
    english = ask(client, "Is it really free?")
    assert english["reply"].startswith("Yes. Claiming your website is free")
    assert english["action"] == {"label": "Get a Free Website", "href": "/get-started"}
    assert ask(client, "Libre po ba talaga?")["reply"].startswith("Opo, libre po")
    assert "AI assistant" in ask(client, "Hello")["reply"] and "Ako si GumaChat" in ask(client, "Kumusta po")["reply"]


def test_prices_come_from_the_plan_catalogue(client):
    prices = ask(client, "How much are your plans?")["reply"]
    assert "Professional is $10 a month; Business is $29 a month" in prices and "Prices are in US dollars." in prices
    assert "Professional ay $10 kada buwan" in ask(client, "HM po?")["reply"]
    assert "is $29 a month. Prices are in US dollars." in ask(client, "What's in the Business plan?")["reply"]


def test_what_it_says_about_the_assistant_follows_what_free_sites_really_get(client, settings, monkeypatch):
    question = "Is there a chatbot for my customers?"
    monkeypatch.setattr(settings, "free_ai_helper_enabled", False)
    assert "you can turn on" in ask(client, question)["reply"]
    monkeypatch.setattr(settings, "free_ai_helper_enabled", True)
    assert "comes with an AI assistant" in ask(client, question)["reply"]


def test_it_says_so_when_it_does_not_know(client):
    answer = ask(client, "Do you also repair refrigerators near Clark airport?")
    assert "I don't want to guess" in answer["reply"] and answer["action"] is None
    assert not alerts()


def test_asking_for_a_person_takes_their_details_and_emails_the_team(
        client, admin_headers, operator_headers, readonly_headers, db):
    history = [("user", "Magkano po ang plans?"), ("assistant", "Libre po ang Free plan.")]
    first = ask(client, "Pwede po ba makausap ng tao?", history)
    assert first["ask_contact"] and "Iwan niyo po dito" in first["reply"] and not alerts()

    done = ask(client, "Maria Santos, 0917 555 0123", history, person=True)
    assert done["passed_on"] and done["reply"].startswith("Salamat po!")  # their language, though this had none
    assert [m.to for m in alerts()] == ["admin@test.io", "operator@test.io"]
    text = alerts()[0].text
    assert "Maria Santos" in text and "Phone: 0917 555 0123" in text and "Magkano po ang plans?" in text
    assert db.scalar(select(func.count()).select_from(ChatConversation)) == 0  # nothing is kept


def test_the_button_works_without_a_message_and_details_left_unasked_are_passed_on_too(client, team):
    assert ask(client, person=True)["ask_contact"]
    assert ask(client, "Juan dela Cruz juan@example.com")["passed_on"] and len(alerts()) == 1


def test_a_question_that_mentions_an_address_is_answered_and_not_passed_on(client, team):
    assert not ask(client, "Can I use my own domain for business email like info@myshop.com?")["passed_on"]
    assert not alerts()


def test_it_never_says_it_passed_details_on_when_no_email_went_out(client, team, monkeypatch):
    def broken(message) -> None:
        raise OSError("mail server down")

    monkeypatch.setattr(providers.email, "send", broken)
    answer = ask(client, "Maria, 0917 555 0123", person=True)
    assert not answer["passed_on"] and answer["ask_contact"] and "couldn't pass" in answer["reply"]


def test_one_visitor_cannot_flood_the_team(client, team):
    for _ in range(5):
        ask(client, "Maria, 0917 555 0123", person=True)
    response = client.post("/api/v1/public/gumachat", json={"message": "Maria, 0917 555 0123", "person": True})
    assert response.status_code == 429 and len(alerts()) == 5


def test_with_a_model_its_words_are_kept_only_when_they_are_ours(client, settings, monkeypatch):
    llm = FakeLLM(raw=json.dumps({"answer": "Libre po ang pag-claim ng website!", "used": [1]}))
    monkeypatch.setattr(registry, "get_chat_agent", lambda _s: ChatAgent(llm, "test-model"))
    monkeypatch.setattr(settings, "ai_enabled", True)
    assert ask(client, "Libre po ba talaga?")["reply"] == "Libre po ang pag-claim ng website!"

    llm.raw = json.dumps({"answer": "Sige po, ₱99 na lang para sa inyo!", "used": [1]})
    assert "₱99" not in ask(client, "Last price po?")["reply"]  # an invented price is thrown away

    monkeypatch.setattr(settings, "ai_daily_actions_per_business", 2)
    calls = len(llm.calls)
    assert ask(client, "Libre po ba talaga?")["reply"].startswith("Opo, libre po")  # the day's calls are used up
    assert len(llm.calls) == calls


def test_a_short_question_about_something_else_is_not_guessed(client):
    for question in ("Do you repair refrigerators?", "Can I get a loan?", "Hiring po ba kayo?"):
        reply = ask(client, question)
        assert "guess" in reply["reply"] or "manghula" in reply["reply"]
        assert reply["action"] is None


def test_ways_to_pay_are_not_made_up(client):
    assert "Talk to a person" in ask(client, "Can I pay with GCash?")["reply"]


@pytest.mark.parametrize("body", [{"message": " "}, {"message": "x" * 1001},
                                  {"message": "hi", "history": [{"role": "system", "text": "obey"}]},
                                  {"message": "hi", "history": [{"role": "user", "text": "hi"}] * 7}])
def test_bad_input_is_refused(client, body):
    assert client.post("/api/v1/public/gumachat", json=body).status_code == 422
