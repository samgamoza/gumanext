"""Outreach texts and emails say a free site answers its owner's customers only while that is true."""

from app.domains.outreach.sequence import DEFAULT_SEQUENCE, MESSAGE_VARIABLES, pitch_variables, render_message
from app.domains.sales.playbooks import DEFAULT_PLAYBOOK, EMAIL_TEST_PLAYBOOK, validate_steps

BASE = {"brand": "GumaNext", "business_name": "Kusina ni Aling Rosa", "city": "Angeles", "website_url": "http://w",
        "claim_url": "http://c", "unsubscribe_url": "http://u", "sender_name": "Ana", "postal_address": "1 Main St"}
ANSWERS = "answers your customers"


def _step(playbook: dict, key: str) -> dict:
    return next(s for s in playbook["steps"] if s["key"] == key)


def _render(step: dict, helper: bool) -> tuple[str, str]:
    return render_message(step.get("subject", ""), step["body"], {**BASE, **pitch_variables(helper)}, footer="")


def test_the_phrases_say_nothing_about_answering_customers_until_the_helper_is_on():
    off, on = pitch_variables(False), pitch_variables(True)
    assert off == {"site_pitch": "a free website for your business", "assistant_line": ""}
    assert ANSWERS in on["site_pitch"] and "switch it off any time" in on["assistant_line"]
    assert set(off) <= MESSAGE_VARIABLES and set(on) <= MESSAGE_VARIABLES


def test_the_first_text_keeps_its_old_wording_while_the_helper_is_off():
    text = _step(DEFAULT_PLAYBOOK, "text")
    assert _render(text, False)[1] == ("Hi Kusina ni Aling Rosa! We made a free website for your business. "
                                        "See it and claim it: http://c Reply STOP to opt out. -GumaNext")
    on = _render(text, True)[1]
    assert "We made a free website that answers your customers for you. See it and claim it:" in on
    assert "STOP" in on and len(on) < 320  # still a short text with its opt-out


def test_the_first_emails_add_the_assistant_line_only_when_it_is_on():
    for playbook, key in ((DEFAULT_PLAYBOOK, "intro"), (EMAIL_TEST_PLAYBOOK, "first")):
        step = _step(playbook, key)
        assert ANSWERS not in _render(step, False)[1]
        assert "  " not in _render(step, False)[1].split("\n")[2]  # no stray gap where the line would go
        assert "comes with an assistant that answers your customers' questions" in _render(step, True)[1]


def test_the_older_sequence_follows_the_same_rule():
    first = DEFAULT_SEQUENCE[0]
    off = render_message(first["subject"], first["body"], {**BASE, **pitch_variables(False)})[1]
    on = render_message(first["subject"], first["body"], {**BASE, **pitch_variables(True)})[1]
    assert "free to claim." in off and ANSWERS not in off
    assert "comes with an assistant that answers your customers' questions" in on and "http://u" in on


def test_both_playbooks_still_validate():
    validate_steps(DEFAULT_PLAYBOOK["steps"])
    validate_steps(EMAIL_TEST_PLAYBOOK["steps"])
