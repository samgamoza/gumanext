"""What the usage ledger counts, in words a person can check.

Two kinds of row live in `usage_events`:

* **usage**: something the platform did (a conversation, a model call, a run). It measures cost and plan limits.
* **outcome**: a result for the business that a person or a rule confirmed. Only outcomes could ever be billed by
  result, and nothing is billed from this ledger today.

An answer from the assistant is usage, never an outcome: we can't know that it helped. Each definition says what makes
the row true (`verified_by`) and what makes it wrong later (`voided_when`). A row is voided with a reason, not deleted.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class UsageKind(StrEnum):
    AI_CONVERSATION = "ai_conversation"
    AI_ACTION = "ai_action"
    BOOKING_REQUESTED = "booking_requested"
    AUTOMATION_EXECUTED = "automation_executed"
    # Outcomes
    BOOKING_COMPLETED = "booking_completed"
    INQUIRY_RESOLVED = "inquiry_resolved"
    QUALIFIED_LEAD = "qualified_lead"


class Category(StrEnum):
    USAGE = "usage"
    OUTCOME = "outcome"


@dataclass(frozen=True)
class EventDefinition:
    kind: UsageKind
    category: Category
    label: str
    definition: str
    verified_by: str
    voided_when: str | None = None


_ALL = (
    EventDefinition(
        UsageKind.AI_CONVERSATION, Category.USAGE, "Assistant conversations",
        "A visitor started a conversation with the website assistant while the plan's monthly allowance had room.",
        "Counted once, when the conversation starts."),
    EventDefinition(
        UsageKind.AI_ACTION, Category.USAGE, "AI model calls",
        "One request to the AI model to write a reply. Replies looked up from the owner's own text are not counted.",
        "The model's answer, with its token counts."),
    EventDefinition(
        UsageKind.BOOKING_REQUESTED, Category.USAGE, "Booking requests",
        "A customer asked for a time, on the website, in the chat or by phone.",
        "The booking was saved."),
    EventDefinition(
        UsageKind.AUTOMATION_EXECUTED, Category.USAGE, "Automatic follow-ups run",
        "An automatic follow-up ran and at least one of its steps was carried out.",
        "The run's own record. Runs where every step was skipped or failed are not counted."),
    EventDefinition(
        UsageKind.BOOKING_COMPLETED, Category.OUTCOME, "Completed bookings",
        "A booked customer came, and the owner or their staff marked the booking as done.",
        "A signed-in person marks it, after the booking's start time.",
        "The booking is changed to a no-show."),
    EventDefinition(
        UsageKind.INQUIRY_RESOLVED, Category.OUTCOME, "Questions the business answered",
        "A question the assistant couldn't answer was answered by the owner or their staff.",
        "A signed-in person writes the answer."),
    EventDefinition(
        UsageKind.QUALIFIED_LEAD, Category.OUTCOME, "Qualified customers",
        "The owner or their staff moved someone who wrote in, booked or called to Qualified or Won. People the owner "
        "typed in are not counted.",
        "A signed-in person makes the move. Once per person.",
        "The person is moved to Lost."),
)

DEFINITIONS: dict[UsageKind, EventDefinition] = {d.kind: d for d in _ALL}


def cost_micros(prompt_tokens: int, completion_tokens: int, input_per_1k: int | None,
                output_per_1k: int | None) -> int | None:
    """Estimated cost in millionths of the cost currency, or None when no rate has been set. A missing rate must read
    as "unknown", never as "free"."""
    if input_per_1k is None or output_per_1k is None:
        return None
    return round((prompt_tokens * input_per_1k + completion_tokens * output_per_1k) / 1000)
