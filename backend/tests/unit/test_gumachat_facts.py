"""GumaChat's facts: the right one is found for the way owners really ask, in English and Taglish."""

from __future__ import annotations

import pytest

from app.agents.chat_agent import ChatAgent
from app.domains.sales import gumachat

PLANS = [
    {"code": "free", "name": "Free", "price_monthly_cents": 0, "currency": "PHP",
     "description": "Your website on a free GumaNext address, with an AI chat assistant for your visitors "
                    "(a monthly allowance)."},
    {"code": "professional", "name": "Professional", "price_monthly_cents": 64900, "currency": "PHP",
     "description": "Use your own domain and business email, see how many people visit your site, and get ready-made "
                    "posts, text for your Google listing and a plan for showing up in local searches."},
    {"code": "business", "name": "Business", "price_monthly_cents": 184900, "currency": "PHP",
     "description": "For when customers want to book and you can't always reply: bookings, a customer list, "
                    "automatic follow-ups, and a website assistant with no monthly limit."},
]


def found(question: str) -> str:
    known = [*gumachat.platform_facts(site_domain="example.ph", free_helper=True), *gumachat.plan_facts(PLANS)]
    taglish = gumachat.speaks_taglish(question)
    answer = ChatAgent(None, None).answer(
        business="GumaNext", question=question, history=[], greeting="hello", handoff="unknown",
        knowledge=gumachat.knowledge_for(question, known, taglish))
    return answer.sources[0] if answer.sources else answer.strategy


@pytest.mark.parametrize(("question", "key"), [
    ("Is it really free?", "free"), ("libre po ba yung website?", "free"), ("do I need a credit card", "free"),
    ("whats the catch", "catch"), ("scam po ba to?", "catch"),
    ("I want a website for my bakery", "start"), ("paano po magpagawa ng website", "start"),
    ("how can I get started?", "start"), ("gusto ko po magkaroon ng website", "start"),
    ("how long will it take", "time"), ("gaano po katagal gawin?", "time"),
    ("I received a text from you, where can I see my site?", "find"), ("paano po i-claim yung website ko?", "find"),
    ("where did you get my number?", "source"), ("bakit niyo ginawan ng website ang negosyo ko?", "source"),
    ("who can see my preview", "private"),
    ("not interested, stop texting me", "stop"), ("ayoko po, huwag na kayong mag-text", "stop"),
    ("can i change the pictures or photos?", "edit"), ("mali po yung details namin", "edit"),
    ("does it have a chatbot for my customers", "assistant"), ("can my customers book an appointment", "booking"),
    ("pwede ba magpa-book ang customer", "booking"), ("can I use my own .com domain", "domain"),
    ("may sarili na po akong domain", "domain"),
    ("last price po?", "discount"), ("any discount or promo", "discount"), ("may tawad pa ba?", "discount"),
    ("hm po?", "plans"), ("magkano po ang plans niyo?", "plans"), ("what are your prices", "plans"),
    ("how much is the Business plan?", "plan:business"), ("ano po kasama sa Professional?", "plan:professional"),
    ("can I see a sample", "examples"), ("I forgot my password", "sign_in"),
    ("I have a small sari-sari store in Tarlac, how much is a website?", "plan:free"),
    ("are you a real human?", "ai"), ("tao ka ba?", "ai"), ("what does GumaNext do?", "what"),
    ("kumusta", "greeting"), ("hello po", "greeting"),
])
def test_the_right_fact_is_found(question, key):
    assert found(question) == key


@pytest.mark.parametrize("question", [
    "Do you also repair refrigerators near Clark airport?", "What's the weather tomorrow?",
    "Can you lend me 5000 pesos?", "Who won the basketball game last night?", "Do you deliver to Cebu?",
    "Saan ang pinakamalapit na ospital?",
])
def test_anything_else_is_not_guessed(question):
    assert found(question) == "handoff"
