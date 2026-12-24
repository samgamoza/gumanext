# Platform audit and implementation plan (24 December 2026)

How the code stood before this work, what it was missing for the strategy, and what was built. The strategy itself is
in [founder/strategy-v3.md](../founder/strategy-v3.md) and the positioning document beside this file.

**Direction:** a free website first, AI automation as the paid step, and a network of businesses later. One
self-service product, not an agency.

## 1. What was already there

| Area | State | Notes |
|---|---|---|
| Discovery, scoring, website generation, private drafts | Done | Deterministic by default; AI copy is optional |
| Claiming with verification, manual review, password reset | Done | Email link or SMS code; risk scoring; one owner per business |
| Publishing, content editing, photos, domains, business email | Done | Domains and email need outside accounts to go live |
| Plans, prices, entitlements, prepaid billing | Done | Prices editable by an admin; PayMongo needs keys; manual mode charges nothing |
| Tenant separation | Done | Every owner endpoint finds the business from the signed-in user, never from the request |
| Audit log, rate limits, removal requests, contact rules | Done | |
| Website assistant (questions) | Partial | Answers from the owner's own information, but couldn't book, didn't know the hours, and left the owner no list of questions it missed |
| Booking | Partial | No double booking, but no way to move a booking, and messages said "booked" while a request still waited for approval |
| Automatic follow-ups | Partial | Rules, reminders and presets existed; customers couldn't stop the messages |
| Usage tracking | Partial | Conversation counts and tokens per message; no cost, no outcomes, no limit on AI use |
| Investor numbers | Partial | Claims, paid sites, revenue; no activation, activity, cancellations, growth or costs |
| Owner dashboard | Partial | One long page held the overview, editor, photos and billing |
| Staff logins for a business | Missing | One login per business |
| Business insights, spotting a need from real activity | Missing | |
| Starting set-up per type of business | Missing | |

Nothing was found broken. The baseline was 928 passing backend tests, clean lint and a clean type check.

## 2. Decisions

* **Keep the architecture.** One FastAPI application with pure rules in `domains`, use cases in `services`, and one
  PostgreSQL database. Nothing here needed another service, queue or library.
* **Staff get in by exception.** `CustomerService.for_user` stays owner-only, so every existing and future endpoint is
  closed to staff unless it asks for `for_member`.
* **One ledger for usage and outcomes** (`usage_events`). Every row has a unique key, so a repeat counts once, and a
  row that turns out wrong is voided with a reason, never deleted. Nothing in it is charged for.
* **Booking in the chat is rules, not a model.** It can only offer times the booking calendar returns, asks for a clear
  yes, and says "request sent" when the owner still has to approve.
* **AI spending has a ceiling.** Past a daily limit the assistant keeps answering by looking up the owner's own text.
* **Salons and barbershops are data, not code.** Starting services live in `app/domains/booking/presets.json`, keyed by
  business category. Another trade is another entry.
* **No number is made up.** A figure we can't measure is `null` and shows as "Not known yet" with the reason.

## 3. Order of work

1. Homepage wording gaps.
2. Migration `0035`: staff, usage ledger, unanswered questions, booking and opt-out fields.
3. Staff access, metering, AI ceiling.
4. Receptionist and booking workflow, rescheduling, opt-outs, suggested follow-ups, insights.
5. Owner dashboard in nine plain sections.
6. Investor metrics with definitions.
7. [Network extensibility](NETWORK_EXTENSIBILITY.md), documented only.

## 4. Decisions still waiting for people

* Turning on `FREE_AI_HELPER_ENABLED` (needs the chat model hosted, costed and checked).
* Final prices, staff seats per plan, and AI limits. The seats and limits in the code are placeholders.
* Payment keys, SMS gateway, and the lawyer's review of `/privacy` and `/terms`.
* Whether salons and barbershops really are the right first market: it is a hypothesis until a pilot answers it.
