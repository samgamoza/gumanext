# How the network can grow from what exists

The long-term idea is a business network: businesses on GumaNext find suppliers, partners and customers through each
other. None of it is built, and this document does not ask anyone to build it now. It records what the platform
already has that a network would stand on, what is missing, and which signs would say it is time.

## What each step would reuse

| Later idea | Already here | Missing |
|---|---|---|
| Business directory | `businesses` with a stable id, normalized place and category; ownership proven through `claims`; the taxonomy in `domains/taxonomy` | A listing the owner chooses to appear in; a page to search it |
| Supplier matching | Taxonomy categories; services in `business_profiles` | What a business buys and what it supplies; a consent to be contacted by other businesses |
| Business-to-business requests | `contacts` and `contact_activities` as the inbox on the receiving side; `automation_rules` for the follow-up | A request that belongs to two businesses |
| Connected bookings | `appointments`, `ChatBooking` and the public booking endpoints already treat the caller as a stranger with no access | Letting one business book on behalf of a customer |
| Connected payments | `payments` for our own plans only; `domains/billing/gateways` as the shape of a provider | Everything about holding or passing on other people's money: licences, refunds, disputes. Not an extension of plan billing |
| Billing by result | `usage_events` with written definitions, one row per result, and voiding with a reason | Prices, the owner's agreement, and a way to dispute a row |
| Outside tools | `domain_events`, signed webhooks, per-business API keys | Nothing for a first partner |

## Rules that keep the door open

1. **Every row belongs to one business.** Services look records up by `business_id` taken from the signed-in person,
   never from the request. Something shared by two businesses needs its own table with both ids and its own access
   rule. Do not loosen the existing queries.
2. **The business is the unit, not the website.** New features hang off `businesses.id`. A business may later have
   several sites, places or none.
3. **Kinds of business are data.** Starting services live in `domains/booking/presets.json`, categories in the
   taxonomy, looks in template manifests. A new vertical adds entries to those files. If it needs an
   `if category == ...` in shared code, the shape of the data is wrong.
4. **Features ask for an entitlement, not a plan name.** New modules get a `Feature` in `domains/billing/plans.py`.
5. **Say what happened as an event.** Services emit to `domain_events` in the same transaction as the change. A network
   feature can listen without changes to the module that emits.
6. **Consent is per purpose.** A customer who agreed to hear from one business has agreed to nothing else. Contacts,
   conversations and questions are never matched across businesses.

## The smallest first step, when it is time

An opt-in directory: one consent on `businesses` (off by default, recorded in `audit_logs`), one public page listing
businesses that turned it on, by category and city, using only what is already on their public website. It needs no
new relationship between businesses and can be switched off without losing anything.

## When it is time

Start only when all three are true for one city and category. The numbers are for the founders to set.

- Enough owners there use GumaNext every month (*Active businesses*, under Company metrics).
- They come back for the paid automation, not only for the free website.
- Several have asked, unprompted, for suppliers or partners. Write down who asked and for what.

## Not now

No marketplace, no wallet, no payouts, no shared customer profile, no ranking of businesses, and no service split
into its own deployment. Each would add work and risk before anyone has asked for it.
