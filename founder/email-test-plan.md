# Front A: the automated email test

> **Market changed on 26 December 2026: GumaNext launches worldwide, not in the Philippines** ([strategy-v3](strategy-v3.md#where-gumanext-sells)). This test is now the main plan, not one of two. The build status below is newer than the line that says nothing has been built.

21 December 2026. This is the plan for Front A of [strategy-v2.md](strategy-v2.md). **Nothing has been built or sent.** Items marked **guess** are my estimates and need checking.

## The one question

> If a stranger who runs a small business in an English-speaking country gets an email saying their website is ready, how many claim it, how many pay, and what does each paying customer cost, with no human selling?

It tests the claim rate, the pay rate and the cost per customer. It does **not** test demand in the Philippines, what the right price is, or how long customers stay.

## The test in one table

| | |
|---|---|
| Who | Businesses with no website and a listed email. **US first**; New Zealand only if the lawyer clears it |
| How many | **6,000 businesses**: about 5,000 in the US and 1,000 in New Zealand. All US if New Zealand isn't cleared |
| How | 2 emails each: day 0, then day 4 if they haven't claimed. About **11,700 emails** |
| Pace | About 400 a day on weekdays, over 6 weeks, from 10 mailboxes at no more than 40 a day each |
| Offer | The free site, then $10 and $29 a month. **One price only**; 6,000 contacts can't compare two |
| Cost | About **$585** at a **guessed** $0.05 an email, which covers domains and mailboxes. Plus the lawyer, whose fee I don't know |
| Read-out | About day 84, so every contact has at least 14 days |

## Step 0: nothing sends until all of these are true

1. **A lawyer has answered in writing** (questions below).
2. **An admin has marked the email rules "reviewed"** for the US, and for New Zealand if cleared. The app holds any email to a country whose rules haven't been reviewed, so this gate is built in. For New Zealand the app's suggested rule is "consent required" until someone changes it.
3. **You've named the sender** and have a postal address for the footer. The US [accepts a street address, or a registered PO box or private mailbox](https://www.ftc.gov/business-guidance/resources/can-spam-act-compliance-guide-business), but a mailbox with incorrect registration doesn't count. I couldn't open the FTC page itself; this is from a search summary of it.
4. **Test mode works** for the whole path: draft, email, claim, upgrade, payment (see "Payments").
5. **The photo library is reviewed.** 104 pictures are waiting, with 5 flagged to reject.
6. **The Philippine texting stays off.** The outbound engine has no country filter and starts every prospect with a text, so switching it on today would also text Philippine owners. It's off by default and must stay off until the cohort filter below exists.

## Questions for the lawyer

1. May we email a US business at an address listed in a public directory without prior consent, if we identify ourselves, give a postal address and honor opt-outs? Do any US state laws add rules (California, for example)?
2. Does a sender based in the Philippines change anything?
3. For New Zealand: do addresses taken from a business directory or Facebook page count as "conspicuously published" in a business role? About two-thirds of New Zealand's addresses look personal.
4. May we build a private draft from a business's public listing before contacting it, and what must the email say about where we got the details?
5. How long may we keep the addresses of people who don't reply?

Also ask for the answers in writing.

## Sender setup

- **Three look-alike domains**, not `gumanext.dev`, so a spam problem can't damage your main domain. Sender names stay honest: the brand is GumaNext.
- **Own mailboxes, not a bulk email service.** Amazon SES and SendGrid are [reported to forbid unsolicited email](https://inboundlabs.app/blog/smtp-providers-for-cold-email); check each provider's terms yourself.
- **10 mailboxes at no more than 40 a day each.** Sources disagree: some suggest 30–50, one author keeps to 10–15, and Google's own cap is 2,000. Start low and watch.
- **Set up SPF, DKIM and DMARC** on every domain, and a one-click unsubscribe header. Google's bulk-sender rules start at about 5,000 a day to Gmail, so you're below it, but it costs little.
- **Warm up for two weeks** by sending a few emails a day. I haven't sourced exact numbers; ask the mailbox provider.
- **Replies come to those mailboxes.** At the typical 3.4% reply rate ([Instantly's benchmark](https://instantly.ai/cold-email-benchmark-report-2026), a vendor figure) that's about 200 replies over 6 weeks, mostly out-of-office or "no thanks". Budget 15 minutes a day.

## What to build, in order

Sizes are my **guess** for one person.

| # | What | Why | Size |
|---|---|---|---|
| 1 | **Cohort filter and an English email-only playbook** | Only the test businesses get enrolled; no texts, no AI calls. Raise the 100-a-day enrollment limit to about 250 | 1 day |
| 2 | **Country-aware site writing** | The site writer is told to write "for small local businesses in the Philippines" | 1 day, plus reading 30 drafts |
| 3 | **Sending from several mailboxes** | The app sends through one mail account. It needs to rotate, cap each mailbox, and follow the warm-up | 2–3 days |
| 4 | **Footer, headers and tracker** | Add sender name, postal address and the unsubscribe header; today's footer has only an unsubscribe link. **Turn off the open-tracking pixel** the app adds to every outreach email: opens are a weak signal, so the test counts claims and clicks instead | half a day |
| 5 | **Bounce intake** | Read bounce messages from the mailboxes and suppress those addresses. The app has no automatic bounce handling | 2 days |
| 6 | **A payment path for foreign owners** | See below | 3 days, plus account approval |
| 7 | **A report for the test** | Counts by step, country and category | 1 day |

That's about 11–12 working days, so it fits in two or three weeks.

### Build status (22 December 2026)

Items 1–5 and 7 are built and tested; 6 waits for your Paddle answer. **Nothing can send yet:** the test is off
(`EMAIL_TEST_ENABLED=false`), the US email rule is unreviewed, and sender, postal address and mailboxes are empty.

| # | Built as |
|---|---|
| 1 | Playbook **"English email test"** (two emails: day 0, and day 4 if no click or claim start). Enrolls only businesses in `EMAIL_TEST_COUNTRIES` that have an email, a ready draft, and a country email rule an admin has marked reviewed. 200 a day, 6,000 in all, weekdays in the business's own time. Can be limited to some industries (`EMAIL_TEST_INDUSTRIES`). The everyday playbook leaves those countries alone. No texts, no calls. |
| 2 | The site writer is told the business's country and spelling; structured data uses the business's country; the writer's cache is renewed (`content-v3`). **Not fixed:** the photo library is still Philippine in style (food, shops), so start with trades (`EMAIL_TEST_INDUSTRIES`). |
| 3 | `EMAIL_MAILBOXES`: any number of mailboxes, each with a daily cap and an optional warm-up start (4 a day, +2 each day). The test refuses to use the single SMTP account. When all mailboxes are full it waits for tomorrow. |
| 4 | Emails to a business abroad carry sender name, postal address and an unsubscribe link; are held until `SENDER_NAME` and `SENDER_POSTAL_ADDRESS` are set; have no open pixel; and every email has the `List-Unsubscribe` one-click headers. |
| 5 | Bounce intake reads each mailbox's inbox (IMAP) every 10 minutes while the test is on (or `python -m app.cli bounce-intake`): a hard bounce or spam report blocks the address and marks the email. |
| stop rules | The whole test pauses by itself when, after 100 emails, more than 2% bounced or more than 0.1% were marked as spam. Unsubscribes, bounces and complaints are honoured at once. Written complaints still need a person. |
| 7 | `python -m app.cli email-test-report` or `GET /api/v1/pipeline/email-test`: health, per-mailbox use, and counts by step, country and category (sent, bounced, unsubscribed, clicked, claims started and completed, paid). |


## Payments: the awkward part

PayMongo charges in pesos, so a US owner would see "Charged as ₱641.50". The app's own plan was to add Stripe for international customers, but:

- **[Stripe's country list](https://stripe.com/global) doesn't show the Philippines.** Search sources also say its managed product excludes it.
- **Paddle** takes the payment and handles sales tax for you, and several comparison sites say it works with Philippine sellers. **I couldn't confirm this from Paddle's own pages**, so ask Paddle before building. It charges [5% plus 50¢ per payment](https://www.paddle.com/pricing).
- **That fee costs more than the 2.5% I assumed:** $1.00 against $0.25 on the $10 plan, and $1.95 against $0.73 on the $29 plan. The average customer then leaves about **$11.50 a month instead of $12.46**.

**If neither works by day 14,** the fallback is PayMongo's card checkout in pesos. Ask PayMongo whether it accepts foreign cards. The test then measures claims and clicks on "upgrade" well, but under-counts payments.

## Building the list

1. **Take Overture Maps listings** with no website and an email, in business categories (food and drink, shops, services, beauty and wellness, health, trades and repair).
2. **Remove** churches, schools, government offices, chains (a name appearing 4 or more times), duplicate emails, and anyone already in the Philippine list.
3. **Pick 4 US cities** in different time zones, each with at least 1,500 matching listings, so the app's per-timezone quiet hours work. I'll count them when you approve.
4. **Sample evenly across five groups** (food and drink, shops, services and trades, beauty and wellness, health) so you can see which respond.

**New Zealand today:** 18,918 listings with an email and no website. 16,741 are in business categories, and 16,209 of those have a distinct address. **12,877 of the 18,918 (68%) look like personal addresses**, so only the rest are plausible for "published in a business role". There are 2,842 role addresses like info@. Chains aren't a problem: only 13 names appear 4 or more times.

**The US:** 757,098 listings with an email in business categories. Many will be sole traders, who in the US are covered by the same rule.

**Caution:** Overture's data can be old, and some listings have a website it doesn't know about. Expect some bounces. I'll check a sample of 100 by hand before the pilot.

## The two emails

Placeholders in `{{ }}`. Plain text.

**Email 1, day 0**

> Subject: A website for {{ business_name }} is ready
>
> Hi {{ business_name }} team,
>
> I'm {{ sender_name }} at GumaNext. We found {{ business_name }} in public business listings and saw it has no website, so we built a draft from that public information.
>
> It's private. Only people with this link can see it, and nothing is published unless you claim it.
> See your draft: {{ claim_url }}
>
> Claiming is free. If this isn't for you, ignore this email or use the link below and we won't write again.
>
> {{ sender_name }}, GumaNext, {{ postal_address }}
> Unsubscribe: {{ unsubscribe_url }}

**Email 2, day 4**, to those who haven't claimed:

> Subject: Your draft website for {{ business_name }}
>
> Hi, a quick reminder: your draft is still waiting at {{ claim_url }}. It's free to claim, and you can change anything afterwards. If it's not useful, just unsubscribe below and that's the last you'll hear from us.
>
> {{ sender_name }}, GumaNext, {{ postal_address }}
> Unsubscribe: {{ unsubscribe_url }}

Neither message says anything the site can't deliver.

## Timeline

If day 1 is **Monday 4 January 2027**:

| Days | Dates | What happens |
|---|---|---|
| 1–14 | 4–17 Jan | Lawyer; build the seven items; buy domains and mailboxes; start warm-up; Paddle answer |
| 15–28 | 18–31 Jan | Review 100 listings by hand; read 30 drafts; **pilot of 300 emails** around day 22; read it after a week |
| 29–70 | 1 Feb–14 Mar | **Main send**, 6,000 businesses, in weekly steps |
| 71–84 | 15–28 Mar | Wait for stragglers; **read the results** |

If the lawyer takes longer, everything moves later; nothing sends before step 0 is done.

## What we measure

| Step | Expected case* | What it tells you |
|---|---|---|
| Emails sent | about 11,700 | |
| Bounced | under 2% | List quality |
| Replies | about 200 | Mostly noise |
| Claims started | – | Interest |
| **Claims completed** | **about 240 (4%)** | The first real signal |
| Clicked "upgrade" | – | Interest in paying |
| **Paying customers** | **about 12 (0.2%)** | The main number |
| Unsubscribes | under 3% | Annoyance |
| **Cost per paying customer** | **about $49** | Then about 4 months to earn back at $11.50 a month |

*The financial model's expected case: 4% claim, 5% of those pay.

### Stop immediately if

- **Hard bounces** exceed 2% on any day. [One vendor advises under 2%](https://www.lemlist.com/blog/cold-email-benchmarks); fix the list first.
- **Spam complaints** exceed 0.1%. That's 6 in 6,000, and stricter than the 0.3% Google guideline the same source cites.
- **Anyone, including a regulator, complains in writing.**
- **Unsubscribe requests** aren't honored the same day. The US allows 10 business days; promise a day.

## The decision at day 84

My judgement of the cut-offs. The probabilities assume the true rate is exactly the model's low, expected or high case.

| Result | Paying customers | What it means | If the true rate is… |
|---|---|---|---|
| **Go** | 12 or more | Scale the test and build payments for real | Expected: 54% chance of this. High: certain |
| **Change** | 5–11 | Fix one thing (offer, message or price) and test 3,000 more | Expected: 45%. Low: 29% |
| **Stop** | 4 or fewer | Drop this front | Low: 71%. Expected: under 1% |

6,000 contacts can show a clear failure or a clear success, not a close call. A "change" result is the likeliest if the real rate is near the middle.

**What could fool us:**
- **Emails in spam folders** look like low demand. Check by sending to your own test accounts at several mail providers.
- **Curious claims** by people who never intended to pay. That's why the pay rate matters more than the claim rate.
- **Holiday timing.** A send in mid-January to March avoids the end-of-year slump, but check US holidays.
- **Listings that already have websites** will claim and confuse the count. Tag them.

## Budget

| | Amount |
|---|---|
| Emails, domains and mailboxes | About **$585** (guess) |
| Pilot of 300 | Included |
| Payment provider | A fee only on sales |
| Lawyer | **Unknown** |
| Your time | About 12 working days of building (guess), then 15 minutes a day on replies |

## Decisions I need from you

1. **Who is the sender, and what postal address goes in the footer?** I can't make these up.
2. **Which lawyer?** And may I send them the questions above?
3. **Paddle or something else?** I can contact nothing for you; you'd ask Paddle whether a Philippine company can sell through it.
4. **Are you happy to review 30 drafts and 100 listings yourself?**
5. **Do you want me to start the build now,** in the order above? Nothing would send, since the engine stays off and the rules stay unreviewed.

## Where the numbers come from

- **Listings:** Overture Maps, release of 16 December 2026, counted 21 December.
- **Expected-case rates:** the [financial model](../finance/GumaNext-financial-model.xlsx). The $0.05 an email, mailbox limits, build sizes and cut-offs are my guesses.
- **Rules:** the FTC and DIA pages I could open, plus search summaries; a lawyer must confirm.
