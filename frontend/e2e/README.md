# End-to-end tests

Browser tests of the journeys that matter most, run with Playwright against a real backend.

```bash
cd frontend
pnpm exec playwright install chromium   # once per machine
pnpm e2e                                # everything
pnpm e2e owner/claim                    # one file
pnpm e2e --project=phone                # the owner journeys at phone size
pnpm e2e:ui                             # watch and debug
```

A run takes about two minutes. It needs the backend's virtualenv (`backend/.venv`) and nothing else: no
Docker, no running servers.

## What a run does

`playwright.config.ts` starts two servers of its own and stops them afterwards:

1. **The API** (`support/start-api.mjs`): a new SQLite database, migrated; plans, templates, a staff account
   and the fictional demo businesses; a private draft website and a private claim link for each. Email and SMS
   use the "console" senders, which write every message to a log.
2. **The portal**: a production build in its own folder (`.next-e2e`).

They use ports 8021, 3021 and 8022 (the published websites), so a run never collides with a dev server or touches its data. Everything the
run creates is under `e2e/.tmp/` and is rebuilt each time.

## What is covered

| File | Journey |
|---|---|
| `owner/landing.spec.ts` | Find a public website by its address; find a private draft and get its link by text; unknown address; the page survives a failed prices request; no sideways scroll |
| `owner/claim.spec.ts` | Claim from a private link by text code and by email link; a claimant who is not on record goes to staff review; a bad mobile number; an invalid link |
| `owner/sign-in.spec.ts` | Sign in with a mobile number, wrong password, and the redirects for visitors who are not signed in |
| `owner/portal.spec.ts` | Every section of the owner portal opens for a new owner; a customer's message reaches a free owner; upgrading; then the pilot journey: a visitor books in the website chat, the owner approves and answers a missed question, the customer moves the booking, an invited staff member works with limited access |
| `owner/get-started.spec.ts` | A business with no website asks for one |
| `staff/console.spec.ts` | Every staff page opens; pipeline tabs; a website's editor; adding a staff user who can then sign in |

The owner files run twice, at desktop and at phone size, because owners arrive on phones.

## How the tests are written

* **Selectors are what a person sees**: roles, labels and visible text. No CSS classes.
* **Page objects** (`pages/`) hold the steps of a flow that several tests share.
* **Fixtures** (`fixtures.ts`) hand a test what it needs:
  * `draftFor("...")`: a draft website of the test's own. A claimed site cannot be claimed again, so no two
    tests share one, and the order of tests does not matter.
  * `ownerOf(draft)`: the real owner, using the contact on record. `stranger`: somebody else.
  * `smsCode`, `smsLink`, `emailLink`: read a code or link from the API log, as the owner would from a phone.
  * `staffPage`: a page signed in to the staff console.
* **No fixed waits.** Tests wait on what the page shows.
* **No stored credentials.** The staff password is generated for each run and lives only in `e2e/.tmp/`.

## Adding a test that claims a website

There are nine seeded drafts. Each data-changing test at each screen size needs its own, so add a slot to
`SLOTS` in `fixtures.ts` and check the numbering still fits; `support/seed_state.py` fails early if the seed
ever produces too few.

## Not covered

Paying for a plan, real SMS and email delivery, the dialer, the outbound engine's schedule, custom domains,
the AI features, and browsers other than Chromium. Accessibility is not checked automatically.
