# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Owners of small local businesses outside the Philippines (repair and trades, salons, clinics, cafes) who have no
website. GumaNext launches worldwide, one country at a time, and does not launch in the Philippines, where it could
compete with GumaKart (decided 26 Dec 2026, `founder/strategy-v3.md`). The first country is not decided; the United
States is proposed. Most owners arrive from an email telling them a website for their business is ready to claim.
They did not ask for it, so their first questions are: is this real, is it free, and what happens if I ignore it.

Secondary: owners who heard about it and request a site themselves (`/get-started`).

## Product Purpose

The platform finds local businesses that customers cannot find online, builds each one a private draft website from
its public listing, and tells the owner, by email first. Texts and calls are used only where that country's contact
rules allow them. The owner claims it for free; the site goes live only at claim. The free website is the way in; the
business is monthly subscriptions to AI automation that takes over repeated work such as questions, bookings and
follow-ups (approved 24 Dec 2026, `founder/strategy-v3.md`). Success is an owner claiming their site, using it, and
later paying for the automation they turn out to need.

## Positioning

The website already exists before the owner is asked for anything. Nothing is published without the owner's say.

The offer to owners is "Get your business website free." (24 Dec 2026, see `founder/positioning.md`). The line "A free
website that answers your customers for you" is still used on get-started and in the first text.
Owner-facing pages say that a free site answers customers only while the backend's
`FREE_AI_HELPER_ENABLED` is on, read from `GET /public/features` (`frontend/src/lib/free-helper.ts`). While it is off
they describe only what a free site certainly has, and the paid plans are described by the
problems they solve (repeat questions, bookings, forgotten inquiries), never as "AI staff".

GumaNext is for local businesses that serve customers at a place or in an area. Social sellers belong to GumaKart, whose
market is Southeast Asia. Don't offer GumaNext to them.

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
- Prices are shown in US dollars on the landing page and to businesses abroad; Philippine businesses already on record
  see pesos. **Owners abroad can't pay yet in their own currency:** PayMongo,
  which charges in pesos, is the only payment company connected.
- The app still treats the Philippines as home: it is the default country, calling code and time zone. So forms ask
  for a phone number with its country code. The privacy page names only Philippine law and needs the lawyer.
- `/get-started` asks for the country and offers the ones in `backend/app/domains/geo/countries.py` except the
  Philippines: the EU and EEA, Switzerland, the United Kingdom, the United States, Canada, Australia and New Zealand.
  A request from the Philippines is refused. Philippine businesses already on record are unaffected.
- Drafts are private until claimed. Opt-out: reply STOP to a text, or use the unsubscribe link in an email.

## Brand Commitments

- Name: GumaNext. Tagline: "The Next Step for Every Business". Logo (blue and cyan, supplied
  2026-12-26) cut from the artwork into `frontend/public/brand/gumanext-logo-on-dark.webp` and `gumanext-logo.webp`
  (light surfaces, with darker letters). The artwork's own tagline, "AI Website & Business Automation", is left out.
- Language: plain English first, spelled the way the owner's country does. No Taglish on the pages. GumaChat still
  answers in Taglish when someone writes to it that way.
- Voice: plain, warm, concrete. "Ready", never "live", for a site that has not been claimed.

## Evidence on Hand

- Three real generated sites for sample listings, as screenshots in `frontend/public/examples/`. They are samples,
  not customers, and must be labelled as samples. The businesses are invented (in the US, the UK and Canada), with phone numbers reserved for fiction.
- No customer testimonials, logos or usage figures exist. Do not invent any.

## Product Principles

1. Show the owner their own site before asking for anything.
2. Never publish or claim on someone's behalf.
3. Say what is free and what is not, in the same breath.
4. Make leaving as easy as claiming.

## Accessibility & Inclusion

Phone-first, often on slow connections. Large tap targets, readable contrast, and motion that can be turned off.
