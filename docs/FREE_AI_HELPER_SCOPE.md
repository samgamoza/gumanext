# Scope: the free AI helper on claimed free sites

22 December 2026. This is what it takes to make line C ("A free website that answers your customers for you") true.

**Status, same day: built** on branch `feature/free-ai-helper` (items 1 to 7 below), behind `FREE_AI_HELPER_ENABLED`, which is **off**. What changed from the plan:
- The monthly allowance is a plan feature, `ai_chat_monthly_conversations` (30 on Free and Professional, none on Business), so each plan can differ.
- Owner-written answers stay open to free owners (they make the helper better and cost nothing), so there is no upgrade prompt for them. The upgrade prompt appears when the allowance runs out.
- The widget already told visitors "Automated assistant. Answers come from this website's information.", so item 6 needed no change.
- Owner emails are a first-answer email, a lead email (Free and Professional only; Business owners get theirs from automations), a once-a-month "allowance used" email and a weekly summary. Owners can switch them off on the assistant page.
- Still open: where the chat model runs, its monthly cost, the 20-conversation quality check, and the claim page wording. Line C stays off every owner-facing page until those are done.

The rest of this page is the original scope, from reading the code before anything was built.

## What exists and can be reused

| Piece | Where | What it does today |
|---|---|---|
| Public chat endpoint | `POST /sites/{subdomain}/chat` in `backend/app/api/v1/endpoints/public.py` | Rate limited per visitor and site |
| Chat service | `backend/app/services/chatbot_service.py` | Starts and logs conversations, caps a conversation at 40 turns, captures a visitor's phone or email into the customer list, records tokens per message |
| Knowledge | `backend/app/domains/chatbot/knowledge.py` | Builds answers from the site's own FAQ, services, about and contact facts (BM25 search, no outside service) |
| Answer rules | `backend/app/agents/chat_agent.py`, `domains/chatbot/guardrails.py` | The model may answer only from that knowledge. If it improvises or is down, the best-matching entry is returned as written, or the visitor is handed off |
| The widget | `backend/app/domains/publishing/renderer.py`, fed by `site_features()` | Appears on the published site when chat is on |
| Owner inbox | `frontend/src/app/portal/assistant/page.tsx` | Owner reads conversations |
| Owner email | `automation_service.py` (`notify_owner`) | Sends an email to the owner, but only through Business-plan automations |

## What blocks it on the free plan

1. **The plan check.** `ai_chatbot` is only in the Business plan's features (`backend/app/domains/billing/plans.py`). It is checked in `ChatbotService._chat_site()` and `site_features()`, so a free site shows no widget and the endpoint answers "not available".
2. **It's off by default.** `ChatbotSettings.enabled` defaults to false, and the owner's page for turning it on is behind the same plan gate.
3. **No allowance.** Nothing counts conversations per month.
4. **The owner is told nothing.** The only owner message is the Business-plan automation. A free owner would never learn the helper answered someone.

## What to build

| # | Change | Notes | Size (estimate) |
|---|---|---|---|
| 1 | **Free plan gets a limited chat.** Add `ai_chatbot: True` and a new `ai_chat_monthly_conversations` number to the Free plan; Business has no number. Count `ChatConversation` rows for the business this calendar month (channel `site`) | No new table. The number is the **guess of 30**; set it from measured cost (see below) | Small |
| 2 | **Past the allowance, hand off, don't stop.** Reply with the handoff message and keep capturing the visitor's phone or email (no model needed). Tell the owner they've hit the allowance and what Business adds | Needs your call: see decision 1 | Small |
| 3 | **Turn it on at claim.** When a claim completes and the site publishes, create the chat settings enabled, build its knowledge, and republish. Add a one-off command to switch it on for sites already claimed | Owner can switch it off in one tap. The claim page must say it's on | Small |
| 4 | **Tell the owner.** An email the first time the helper answers anyone, an email each time a visitor leaves contact details, and a weekly "your site answered N questions" digest. Needs two new columns on the chat settings (last notified, last digest) and one migration (0033), plus a worker job like the bounce check | Email only at first. A text to the owner is a separate consent question for the lawyer | Medium |
| 5 | **Owner page for the free plan.** Today the whole assistant page is blocked for free owners. Show the allowance used, recent conversations, the off switch and the upgrade prompt for owner-written answers and more conversations | The `FeatureGate` component needs a "limited" mode | Small to medium |
| 6 | **Visitor disclosure.** The widget should say it's an automated assistant answering from this business's own information. I haven't read the widget's code to see whether it does | Needed for honesty with the owner's customers | Small |
| 7 | **Tests and checks.** Plan limit, cap reached, auto-on at claim, notification sent once, existing Business behaviour unchanged. Then the backend slices, ruff, migration up and down, and a browser check of a free site's widget | | Medium |

**Rough total: 3 to 4 days for one developer.** That's my estimate, not a measurement. It excludes the model hosting decision below.

## The real blocker is the model, not the code

- The chat model is a **self-hosted open model** (Qwen 14B through vLLM, Ollama or llama.cpp). `AI_ENABLED` is off by default. See `llm_*` in `backend/app/core/config.py`.
- Free chat on every claimed site means that model server must run all day. That is a **fixed cost** (a GPU machine or a hosted model), not a per-conversation one. I don't know whether the Proxmox staging VM has a GPU.
- With the model off or down, chat still works but only returns the best-matching entry as written. That is honest but it won't feel like "answers your customers for you".
- Every chat message already records prompt and completion tokens and latency, so cost and quality can be measured from a pilot. **I have no measured cost per free site.** The financial model has no line for it either.

## What I haven't checked

- Where exactly a claim completes and the site publishes (`ClaimService.start` and its verification step), so where step 3 hooks in.
- Whether a Customer row on the Free plan exists for every claimed business. `plan_for_business()` treats a business with no customer as unclaimed and gives it no features.
- Whether admins can edit plan feature numbers in Settings, or only prices.
- How good the answers are on thin listings. Many drafts come from a listing with no hours or services, so the helper will hand off often. The hand-off rate is the number to watch.

## What must be true before line C goes on the first text

1. The seven changes above are built and checked.
2. The chat model is hosted somewhere and its monthly cost is known.
3. About 20 test conversations on real drafts give grounded answers, and the hand-off rate is acceptable.
4. The claim page tells the owner the helper is on by default and how to turn it off.

## Decisions for you

1. **Past the allowance:** hand off and capture the visitor's details only (cheapest, protects the paid plan), or keep answering from the site's facts without the model (friendlier, costs little)? I recommend the first.
2. **Owner messages:** email only now, with texts after the lawyer answers? I recommend yes.
3. **The allowance:** keep 30 as a placeholder until a pilot measures real cost?
4. **Where the model runs:** your own GPU machine, or a hosted model with per-use pricing?
