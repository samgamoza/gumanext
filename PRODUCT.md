# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Owners of small local businesses in the Philippines (carinderias, auto shops, clinics, salons) who have no website.
Most arrive on a phone, from a text message or email telling them a website for their business is ready to claim.
They did not ask for it, so their first questions are: is this real, is it free, and what happens if I ignore it.

Secondary: owners who heard about it and request a site themselves (`/get-started`).

## Product Purpose

The platform finds local businesses that customers cannot find online, builds each one a private draft website from
its public listing, and tells the owner by text, email or a call. The owner claims it for free; the site goes live
only at claim. The free website is the way in; the business is monthly subscriptions to AI automation that takes over
repeated work such as questions, bookings and follow-ups (approved 24 Dec 2026, `founder/strategy-v3.md`). Success is an
owner claiming their site, using it, and later paying for the automation they turn out to need.

## Positioning

The website already exists before the owner is asked for anything. Nothing is published without the owner's say.

The offer to owners is "Get your business website free." (24 Dec 2026, see `founder/positioning.md`). The line "A free
website that answers your customers for you" is still used on get-started and in the first text.
Owner-facing pages say that a free site answers customers only while the backend's
`FREE_AI_HELPER_ENABLED` is on, read from `GET /public/features` (`frontend/src/lib/free-helper.ts`). While it is off
they describe only what a free site certainly has, and the paid plans are described by the
problems they solve (repeat questions, bookings, forgotten inquiries), never as "AI staff".

## Operating Context

Owners open a private claim link on a phone, look at their own draft, confirm details, verify by email link or SMS
code, and the site publishes. Staff run discovery, drafts and outreach from the admin dashboard.

## Capabilities and Constraints

- Free plan: hosted site on a `gumanext.dev` address. Paid plans add a custom domain, business email, booking,
  chat. Voice AI (an AI receptionist) is not offered until a phone line is connected. Prices come from the plans API;
  the reasoning is in `founder/pricing.md`, and no owner has been asked yet what they would pay.
- Site addresses are on `gumanext.dev` for now. That domain is provisional, not final (confirmed 2026-12-20); it is one
  setting, `PUBLIC_SITE_DOMAIN` / `NEXT_PUBLIC_SITE_DOMAIN`.
- The brand is GumaNext (confirmed 2026-12-20), for owners, the staff console and internal names alike. The
  owner-facing name lives in one place: `backend/app/core/brand.py` and `frontend/src/lib/brand.ts`.
- Drafts are private until claimed. Opt-out: reply STOP to a text, or use the unsubscribe link in an email.

## Brand Commitments

- Name: GumaNext. Tagline: "The Next Step for Every Business". Logo (blue and cyan, supplied
  2026-12-26) cut from the artwork into `frontend/public/brand/gumanext-logo-on-dark.webp` and `gumanext-logo.webp`
  (light surfaces, with darker letters). The artwork's own tagline, "AI Website & Business Automation", is left out.
- Voice: plain, warm, concrete. "Ready", never "live", for a site that has not been claimed.

## Evidence on Hand

- Three real generated sites for sample listings, as screenshots in `frontend/public/examples/`. They are samples,
  not customers, and must be labelled as samples.
- No customer testimonials, logos or usage figures exist. Do not invent any.

## Product Principles

1. Show the owner their own site before asking for anything.
2. Never publish or claim on someone's behalf.
3. Say what is free and what is not, in the same breath.
4. Make leaving as easy as claiming.

## Accessibility & Inclusion

Phone-first, often on slow connections. Large tap targets, readable contrast, and motion that can be turned off.
