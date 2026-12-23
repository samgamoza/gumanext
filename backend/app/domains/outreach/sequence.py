"""Outreach follow-up sequence (Day 0 / 3 / 7 / 14) and message rendering.

Templates are operator-editable, so they render in a Jinja2 sandbox.
Every message carries an unsubscribe link (communications compliance).
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from jinja2 import TemplateError, meta
from jinja2.sandbox import SandboxedEnvironment

_FOOTER = (
    "\n\n--\nYou are receiving this because {{ business_name }} is listed in a public business directory."
    "\nUnsubscribe: {{ unsubscribe_url }}"
)
# For a business abroad (CAN-SPAM and similar rules): who is writing, a postal address, a way out.
FOREIGN_FOOTER = (
    "\n\n--\n{{ sender_name }}, {{ brand }}\n{{ postal_address }}"
    "\nYou are receiving this because {{ business_name }} is listed in a public business directory."
    "\nUnsubscribe (we will not write again): {{ unsubscribe_url }}"
)

def pitch_variables(free_helper: bool) -> dict[str, str]:
    """The two phrases in a message that say what a claimed free site does. A message may say it answers the
    owner's customers only while the assistant really is switched on at claim (`FREE_AI_HELPER_ENABLED`); until
    then they read as plain "free website" and nothing else."""
    if free_helper:
        return {
            "site_pitch": "a free website that answers your customers for you",
            "assistant_line": ("It comes with an assistant that answers your customers' questions from your own "
                               "details, and you can switch it off any time."),
        }
    return {"site_pitch": "a free website for your business", "assistant_line": ""}


DEFAULT_SEQUENCE: list[dict[str, Any]] = [
    {
        "step": 0,
        "day": 0,
        "subject": "We Built a Website for Your Business",
        "body": (
            "Hi {{ business_name }},\n\n"
            "We noticed your business has limited online presence.\n\n"
            "We have already created a professional website for you, and it is free to claim."
            "{% if assistant_line %} {{ assistant_line }}{% endif %}\n\n"
            "View it here:\n{{ website_url }}\n\n"
            "You can claim ownership for free:\n{{ claim_url }}\n\n"
            "Regards,\n{{ brand }}"
        ),
    },
    {
        "step": 1,
        "day": 3,
        "subject": "Reminder: your free website for {{ business_name }}",
        "body": (
            "Hi {{ business_name }},\n\n"
            "Just a reminder that your website is live at {{ website_url }}.\n"
            "Claim it for free to edit your details: {{ claim_url }}\n\nRegards,\n{{ brand }}"
        ),
    },
    {
        "step": 2,
        "day": 7,
        "subject": "How a website helps {{ business_name }} get found",
        "body": (
            "Hi {{ business_name }},\n\n"
            "Customers in {{ city }} search online before they call. Your website makes it easy for them to "
            "find your services, phone number and location.\n\n"
            "See it here: {{ website_url }}\nClaim it for free: {{ claim_url }}\n\nRegards,\n{{ brand }}"
        ),
    },
    {
        "step": 3,
        "day": 14,
        "subject": "Final reminder: claim your website",
        "body": (
            "Hi {{ business_name }},\n\n"
            "This is our last reminder about the website we built for you: {{ website_url }}\n"
            "Claim it any time: {{ claim_url }}\n\nRegards,\n{{ brand }}"
        ),
    },
]

_env = SandboxedEnvironment(autoescape=False)


def render_message(subject: str, body: str, variables: dict[str, Any], footer: str | None = None) -> tuple[str, str]:
    rendered_subject = _env.from_string(subject).render(**variables).strip()
    rendered_body = _env.from_string(body + (_FOOTER if footer is None else footer)).render(**variables)
    return rendered_subject, rendered_body


# An email that failed to send is tried again after each of these waits; after the last one it stays failed.
EMAIL_RETRY_AFTER = (timedelta(minutes=15), timedelta(hours=2))
MESSAGE_VARIABLES = frozenset({"brand", "business_name", "city", "website_url", "claim_url", "unsubscribe_url",
                               "sender_name", "postal_address", "site_pitch", "assistant_line"})


def check_template(text: str, allowed: frozenset[str] = MESSAGE_VARIABLES) -> None:
    """Raise ValueError unless `text` is a template that will render at send time: valid syntax, only the
    variables a message is given (a misspelt one would silently render as nothing), and a clean trial render."""
    if not isinstance(text, str):
        raise ValueError("must be text")
    try:
        unknown = sorted(meta.find_undeclared_variables(_env.parse(text)) - allowed)
        if unknown:
            raise ValueError(f"unknown variable {', '.join(unknown)} (available: {', '.join(sorted(allowed))})")
        _env.from_string(text).render(**dict.fromkeys(allowed, "sample"))
    except TemplateError as exc:
        raise ValueError(f"template error: {exc}") from exc


def validate_sequence(sequence: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen = set()
    for item in sequence:
        if not {"step", "day", "subject", "body"} <= item.keys():
            raise ValueError("each sequence step needs step, day, subject and body")
        if item["step"] in seen:
            raise ValueError(f"duplicate step {item['step']}")
        seen.add(item["step"])
        _env.parse(item["subject"])
        _env.parse(item["body"])
    return sorted(sequence, key=lambda s: s["step"])
