"""GumaChat's facts: the right one is found for the way owners really ask, in English and Taglish."""

from __future__ import annotations

import pytest

from app.agents.chat_agent import ChatAgent
from app.domains.chatbot.knowledge import KnowledgeItem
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
        knowledge=[KnowledgeItem(f.key, f.title, f.says.to(taglish)) for f in known],
        search=gumachat.search_words(question, known))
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
    ("how much is the Business plan?", "plans"), ("ano po kasama sa Professional?", "plan:professional"),
    ("can I see a sample", "examples"), ("I forgot my password", "sign_in"),
    ("I have a small sari-sari store in Tarlac, how much is a website?", "free"),
    ("are you a real human?", "ai"), ("tao ka ba?", "ai"), ("what does GumaNext do?", "what"),
    ("kumusta", "greeting"), ("hello po", "greeting"),
    ("so the website costs nothing?", "free"), ("wala po bang bayad ang website?", "free"), ("is this legit", "what"),
    ("legit po ba kayo?", "what"), ("why are you giving websites for free?", "catch"),
    ("I want to have a website for my salon", "start"), ("paano po mag-avail", "start"),
    ("gawan niyo po ako ng website", "start"), ("how many days before my website is ready?", "time"),
    ("ilang araw po bago matapos?", "time"), ("I got an email about my website", "find"),
    ("how do I claim my website?", "find"), ("nasaan na po ang website ko", "find"),
    ("where did you get my details", "source"), ("saan niyo po nakuha number ko", "source"),
    ("is my website public already?", "private"), ("please remove me from your list", "stop"),
    ("hindi po ako interesado", "stop"), ("can I edit my website myself", "edit"),
    ("pwede ko po bang palitan ang photos?", "edit"), ("can the AI answer my customers at night", "assistant"),
    ("do you have online booking?", "booking"), ("can people make appointments on my site?", "booking"),
    ("pwede po bang mag-book online ang customers ko", "booking"), ("does it have a customer list", "customers"),
    ("can I have my own domain", "domain"), ("pwede po ba .com", "domain"),
    ("can you give me a discount?", "discount"), ("may promo po ba ngayon?", "discount"),
    ("how much per month?", "plans"), ("magkano po monthly", "plans"), ("price list please", "plans"),
    ("what plans do you have?", "plans"), ("what do I get with the Business plan", "plan:business"),
    ("show me examples", "examples"), ("may sample po ba kayo?", "examples"), ("how do I log in", "sign_in"),
    ("nakalimutan ko po password ko", "sign_in"), ("robot ka ba?", "ai"), ("am I talking to a real person", "ai"),
    ("ano po ba ang GumaNext?", "what"), ("can I pay using GCash", "payment"),
    ("tumatanggap po ba kayo ng GCash?", "payment"), ("how do I pay for a plan?", "payment"),
    ("do you sell my data?", "privacy"), ("safe po ba ang info ko?", "privacy"), ("libre lang po ba talaga?", "free"),
    ("is there a hidden charge?", "free"), ("bakit po libre?", "free"), ("is this a scam", "catch"),
    ("make me a website please", "start"), ("gusto ko po ng website para sa carinderia ko", "start"),
    ("how do I register?", "start"), ("kailan po matatapos ang website?", "time"), ("how fast can I have it", "time"),
    ("I got a text message from you", "find"), ("paano i-claim", "find"), ("where do I find my website", "find"),
    ("how did you get my number", "source"), ("can other people see my preview?", "private"),
    ("stop sending me texts", "stop"), ("ayoko na po ng messages niyo", "stop"), ("the details are wrong", "edit"),
    ("can I change the design?", "edit"), ("pwede bang baguhin ang text?", "edit"),
    ("may AI po ba na sasagot sa customers?", "assistant"), ("does the chatbot reply to customers", "assistant"),
    ("can customers reserve a table", "booking"), ("pwede bang magpa-appointment?", "booking"),
    ("do you send reminders to customers?", "customers"), ("can I use my own .ph domain name", "domain"),
    ("do I get a business email", "domain"), ("lower price please", "discount"),
    ("pwede po bang tawaran?", "discount"), ("how much is it?", "plans"), ("magkano?", "plans"),
    ("what's the monthly fee", "plans"), ("magkano po ang Business plan", "plan:business"),
    ("ano meron sa Free plan?", "plan:free"), ("can I see a sample website?", "examples"),
    ("patingin po ng sample", "examples"), ("can't sign in", "sign_in"), ("paano mag-login", "sign_in"),
    ("are you a bot", "ai"), ("tao po ba kausap ko?", "ai"), ("what is GumaNext", "what"),
    ("do you accept Maya?", "payment"), ("paano po magbayad?", "payment"),
    ("is my information private and safe?", "privacy"), ("is hosting free too?", "free"),
    ("may babayaran po ba ako?", "free"), ("can you build a site for my restaurant?", "start"),
    ("pagawa po ng website", "start"), ("kailan po magiging ready?", "time"),
    ("I have a claim link, what now?", "find"), ("who gave you my number", "source"),
    ("is my draft website private", "private"), ("don't text me again", "stop"),
    ("can I update my opening hours", "edit"), ("mali po ang address ng shop", "edit"),
    ("will the assistant reply when I'm asleep", "assistant"), ("can clients schedule a visit", "booking"),
    ("do I get a list of my customers", "customers"), ("I already have a domain", "domain"),
    ("any promo this month", "discount"), ("how much are the paid plans", "plans"),
    ("magkano po yung Professional", "plan:professional"), ("what's included in Business", "plan:business"),
    ("do you have samples I can look at", "examples"), ("forgot password", "sign_in"), ("is this a robot", "ai"),
    ("do you take credit cards", "payment"), ("will you share my information", "privacy"),
])
def test_the_right_fact_is_found(question, key):
    assert found(question) == key


@pytest.mark.parametrize("question", [
    "Do you also repair refrigerators near Clark airport?", "What's the weather tomorrow?",
    "Can you lend me 5000 pesos?", "Who won the basketball game last night?", "Do you deliver to Cebu?",
    "Saan ang pinakamalapit na ospital?",
    # Short ones, where a single word in common used to be enough for a confident wrong answer.
    "Do you repair refrigerators?", "Do you deliver pizza?", "Can you fix my phone?", "How old are you?",
    "What time is it?", "Do you sell cars?", "Can I get a loan?", "Do you have parking?", "Are you hiring?",
    "Who is the president?", "Tell me a joke", "Do you repair aircon?", "Can you do my homework?", "Do you offer SEO?",
    "Do you run Facebook ads?", "Can you make a logo?", "Do you make mobile apps?", "May aircon repair po ba kayo?",
    "Nagde-deliver po ba kayo?", "Pwede po ba mag loan?", "Hiring po ba kayo?", "Anong oras na?", "Kumain ka na ba?",
    "Gumagawa po ba kayo ng app?", "I love you", "pizza", "Do you fix laptops?", "Can you get me a taxi?",
    "What day is it today?", "Where can I buy shoes?", "Do you make cakes?", "How tall is Mount Apo?",
    "Can you write my essay?", "Is it going to rain?", "Do you have a branch in Davao?", "What's your phone number?",
    "Can I change my flight?", "How do I cook adobo?", "Do you clean houses?", "Who made you happy today?",
    "Are you open on Sunday?", "Can you call me a doctor?", "Do you need a driver?", "My phone is broken",
    "Can you see me?", "I need a job", "Send me money", "Do you repair shoes?", "What is the capital of France?",
    "How much is a kilo of rice?", "How much is an iPhone?", "Magkano po ang bigas?",
    "Nag-aayos po ba kayo ng cellphone?", "Saan po pwede bumili ng gamot?", "May trabaho po ba?", "Pautang naman po",
    "Ano ang ulam mo?", "Marunong ka bang magluto?", "Uulan po ba bukas?", "Magkano po ang pamasahe papuntang Baguio?",
    "Naglilinis po ba kayo ng aircon?", "Sino ang presidente ngayon?", "Pwede ba kitang ligawan?",
    "May bakante po ba kayong kwarto?", "Kailan ang fiesta?", "Tumatanggap po ba kayo ng walk-in?", "Do you fix cars?",
    "Can you book me a hotel?", "What's the score?", "Do you sell phones?", "Where is the nearest mall?",
    "How do I lose weight?", "Can you translate this?", "What is 5 times 7?", "Do you do plumbing?",
    "Is the bank open?", "Can you help me move house?", "How far is the moon?", "Do you know my wife?",
    "I lost my wallet", "My sink is leaking", "What's a good movie?", "Can I borrow money?", "Can you send flowers?",
    "How much is a haircut?", "How much is a plane ticket?", "Magkano po ang gupit?",
    "Magkano po ang isang sako ng semento?", "Nagbebenta po ba kayo ng motor?", "May tubero po ba kayo?",
    "Saan po ang terminal ng bus?", "Anong oras kayo nagsasara?", "Pahingi po ng load", "Masarap po ba ang lechon?",
    "May boyfriend ka na ba?", "Sino ang nanalo kagabi?", "Paano po magluto ng sinigang?", "Nagpapaupa po ba kayo?",
    "May klase po ba bukas?", "Pwede po ba ako mag-apply ng trabaho?", "Nawala po ang aso ko",
    "What are your store hours?", "Do you accept walk-ins?", "Do you deliver to Makati?", "Can you check my order?",
    "Where is my parcel?", "Do you paint houses?", "Can you read my palm?", "What's for dinner?",
    "How do I get to the airport?", "Do you sell rice?", "Can you find me a wife?", "Is there a flight tonight?",
    "Do you repair TVs?", "How much is the bus fare?", "Who is Jose Rizal?", "Magkano po ang isda?",
    "Nag-aayos po ba kayo ng gripo?", "May vacant pa po ba?", "Paano pumunta sa Clark?", "Kumusta ang panahon?",
    "Pwede po ba magpa-masahe?", "Bukas po ba kayo?", "Ano ang lotto results?", "May sakit po ang anak ko",
    "Saan makakabili ng sasakyan?",
])
def test_anything_else_is_not_guessed(question):
    assert found(question) == "handoff"
