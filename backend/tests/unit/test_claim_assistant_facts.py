"""Claim assistant facts (A7c): person requests and plan prices."""

from __future__ import annotations

import pytest

from app.domains.claims.assistant import business_facts, plan_facts, platform_facts, wants_person


@pytest.mark.parametrize("text", ["Can I talk to a person?", "I want to speak with someone", "real person please",
                                  "pwede makausap ng tao", "Tawagan mo ako", "call me tomorrow",
                                  "Can I chat with your team?"])
def test_person_requests_are_recognized(text):
    assert wants_person(text)


@pytest.mark.parametrize("text", ["Is it free?", "Who made this website?", "personal email ok?",
                                  "Can I change the photos?"])
def test_ordinary_questions_are_not_person_requests(text):
    assert not wants_person(text)


def test_plan_facts_quote_catalogue_prices():
    plans = [{"code": "free", "name": "Free", "description": "Hosted website.", "price_monthly_cents": 0,
              "currency": "PHP"},
             {"code": "professional", "name": "Professional", "description": "Custom domain.",
              "price_monthly_cents": 49900, "currency": "PHP"},
             {"code": "x", "name": "Odd", "description": "", "price_monthly_cents": 12345, "currency": "USD"}]
    facts = {f.key: f.content for f in plan_facts(plans)}
    assert facts["plan:free"].startswith("Free (free)")
    assert "₱499 per month" in facts["plan:professional"]
    assert "$123.45 per month" in facts["plan:x"]
    assert plan_facts([]) == []


def test_platform_facts_only_promise_what_applies():
    without = {f.key: f.content for f in platform_facts(expires_at=None, has_email=False, has_phone=False)}
    assert "SMS" not in without["how"] and "right away" not in without["how"]
    assert "stops working" not in without["ignore"]
    draft = business_facts(name="Reyes Bakery", services=["Bread"], city="Angeles City", province=None)
    assert "Reyes Bakery in Angeles City" in draft[0].content and "Bread" in draft[0].content


def test_the_assistant_is_described_as_answering_visitors_only_when_it_is_switched_on_at_claim():
    off = {f.key: f.content for f in platform_facts(expires_at=None, has_email=True, has_phone=False)}
    on = {f.key: f.content for f in platform_facts(expires_at=None, has_email=True, has_phone=False,
                                                   free_helper=True)}
    assert "available in your account once you've claimed" in off["visitors"] and "comes with" not in off["visitors"]
    assert "comes with an AI assistant" in on["visitors"] and "monthly allowance" in on["visitors"]
