# Campaigns outside the Philippines, and who may be contacted

A discovery campaign now has a **country**. The country decides which sources can be used, how phone numbers are
read, whose clock quiet hours follow, and which contact rules apply. Without a country it is the Philippines, and
every existing campaign works exactly as before.

## The flow

1. **Sweep** (Discovery): cities x categories x sources in one country, on the worker, as before.
2. **Import**: each listing is normalized in its own country (a Norwegian number keeps +47; a German `030…` becomes
   49 30…), de-duplicated per country, and scored for opportunity like any other business.
3. **Isolate**: every outbound step asks the country's contact rules (below) before it acts. Businesses that may be
   contacted go on; those that need consent wait, without the step being marked as done, so it goes out the moment
   consent is on record.
4. **CRM and dialer**: consenting businesses reach the dialer with their own timezone, calling code and an AI
   disclosure. Call results come back into the CRM and record what the business agreed to.

## Countries

`backend/app/domains/geo/countries.py`: the Philippines, the EU, EEA, Switzerland and the UK, and the United States,
Canada, Australia and New Zealand (37 countries). In the United States, Canada and Australia a city may name its state
or province ("Springfield, Illinois"; `geo/regions.py`): it picks the right city, and quiet hours follow its time
zone. Where the region isn't known, outreach waits until it is a decent hour in every zone of the country.

| Country | AI call without consent |
|---|---|
| EU, EEA, Switzerland, UK, Canada | Never. Fixed in code (ePrivacy art. 13, PECR reg. 19, CRTC automatic dialling rules). |
| United States | Only a confirmed business landline, once the rule is reviewed. Fixed in code for the rest (47 CFR 64.1200(a)). |
| Australia, New Zealand | Not until an admin reviews the rule. No rule specific to AI voices was found: ask a lawyer. |

### US number checks

A listing doesn't say whether a number is a mobile. With `LINE_LOOKUP_PROVIDER=twilio`, `TWILIO_ACCOUNT_SID` and
`TWILIO_AUTH_TOKEN` set, a number is looked up just before an AI call that would otherwise be allowed (each lookup is
billed). Only "landline" owned by a "business" passes; the answer is kept for 14 days (`phone_line_checks`). Sole
traders and health care are never called this way. Without the service, no US AI call goes out without consent. It has
not been run against a live Twilio account.
Add a country there, with its calling facts checked, before a campaign can target it.

## Sources

| Source | Where | Cost | Phones | Notes |
|---|---|---|---|---|
| OpenStreetMap (Overpass) | Any country | Free | Often | City looked up by its exact local or English name inside the country. The public server is sometimes at capacity; a failed query is a warning and the sweep goes on. |
| Google Places | Any country | Paid per request | Yes | **Leave off unless Google agrees in writing:** its Places policies forbid storing results other than the place ID, and a sweep stores them. Needs `GOOGLE_MAPS_API_KEY`. Searches with the campaign country's region. |
| Overture Maps (`overture`) | Any country | Free, no key | Most | Open dataset, new release every month (the current one is looked up). DuckDB reads only the box around the city, once per city per sweep, from the one or two files Overture's catalog says cover it. Closed places and records below 0.5 confidence are left out; the named city comes before its neighbours, businesses with a phone come first, and among them those without a website. |
| Norway business register (`brreg`) | Norway | Free, no key | Few | Official register (NLOD licence, attribution required). Searched by activity code and municipality. Gives the legal form, so sole traders are known. Bankrupt and closing businesses are left out. |

Not used, on purpose: yellow-pages sites (Gelbe Seiten, PagesJaunes, Yell and similar). Their terms forbid
copying listings, and EU database rights protect them.

Not connected yet: Belgium's KBO/BCE open data (bulk files, needs a registration), Switzerland's Zefix API (needs
credentials). Germany has no open register API; the map sources cover it.

### Overture's licences

The places theme mixes permissive licences and none is share-alike: CDLA Permissive 2.0 (Meta, Microsoft and most
others), Apache 2.0 (Foursquare) and CC0 (AllThePlaces). Each business keeps its own in `businesses.source_license`.
Using the data needs nothing more. **Passing the data itself on** (an export given to someone else) means including
the CDLA text, and Foursquare's notice for its records: <https://docs.overturemaps.org/attribution/>. City outlines
come from OpenStreetMap's Nominatim (ODbL, one request per city).

Categories map to Overture's names in `app/domains/taxonomy/overture_categories.py`; seven of our types have none
(water refilling, LPG, rice stores, SaaS, home food, food processing, handicrafts) and the sweep says so.

A category is turned into activity codes through our business types (`app/domains/taxonomy/activity_codes.py`),
using the drafted ISIC links and NACE overrides where NACE splits an ISIC class (dentists are 86.23). A code can
also be typed directly as a category, e.g. `10.71`. Norway's register uses the 2025 codes (car repair is 95.31).

### Matching Norwegian listings to the register

Every Norwegian listing from a map source is looked up in the register before import
(`app/services/register_service.py`). A certain match gives it the legal form, organisation number and official
activity, and fills in a missing phone, email or website. That decides its contact rules: a confirmed company is
treated as one, a confirmed sole trader stays protected as a person.

A match is accepted only when the names agree **and** something independent does (`register_match.py`): the same
phone number, or the same name with the same website or postcode. It is refused when two organisations fit, or when
the phone points to one organisation and another has the exact name. An unmatched listing keeps the stricter rules.
On real listings about a third are confirmed (Bergen 38 of 120, Trondheim 40 of 120); most others trade under a
name they did not register.

A matched business that is bankrupt or being wound up is left out. A register entry and a map listing for the same
organisation become one record, also when the register entry was imported earlier. How each was tied is kept in
`businesses.registry_match` (`register`, `phone`, `website`, `postcode`). If the register doesn't answer, the sweep
goes on with a warning. Register data is under NLOD 2.0, which asks for attribution to Brønnøysundregistrene.

## Checking a data vendor before paying

**Discovery > Check a data vendor** (`/admin/discovery/vendor-check`) takes a vendor's sample CSV (up to 500 businesses)
and compares each one with Overture (`business_discovery/vendor_check.py`).

* **Score:** the share of businesses that come with a valid phone or email Overture doesn't have. It is shown with the
  range the whole file would probably fall in (95% Wilson interval), and there is no verdict below 30 businesses.
* **Not counted as added:** a phone or email that differs from Overture's. The file can't say who is right: call a few.
* **Left out of the score:** businesses whose contacts the vendor hid ("03 52** ****"), whose city isn't found, or
  outside the 15 cities with the most rows.
* **Same business** means the same phone or website and a word of the name, or the same name in the same city.
* Nothing is stored: the rows travel with each request. One city is read at a time per server process.

It can't tell whether a number works, how fresh the file is, or whether the vendor picked its best records for the
sample. Ask for a random sample in the cities and trades you would buy. Bought contacts come without consent, so the
contact rules below apply to them unchanged.

## Contact rules

`country_contact_rules`: one rule per country, channel (email, text, call by a person, call by an AI agent) and kind
of business (company, or sole trader). Staff see them at **Contact rules**; admins review them.

* **Unreviewed rules count as "needs consent".** The seeded rules for Belgium, Norway, Switzerland,
  Germany, the UK, US, Canada, Australia and New Zealand are suggestions from a general reading, not legal advice. Each does nothing until an admin reviews it,
  which should follow a check with a lawyer who knows that country.
* **An AI call in Europe always needs prior consent, and no rule can relax that.** Automated marketing calls need
  the callee's prior consent under the ePrivacy Directive (art. 13(1)) and UK PECR (regulation 19).
* **An unknown kind of business is treated as a sole trader** in Europe, the stricter case.
* The Philippines has no rule recorded, so its outreach is unchanged.

`contact_consents`: what a business agreed to, on which channel, how, and the evidence. It is recorded:

* when it asks on a call to be called back (consent to a call by a person; **not** to an AI call);
* when it asks on a call for the link (consent to that text, and to email when it gave an address);
* when the dialer's agent explicitly records consent to a channel, including an AI call
  (`consented_channels` on `POST /public/dialer/outcomes`, `consentedChannels` in GumaDial's feed);
* by staff, with what the business said or wrote (`POST /businesses/{id}/consents`).

"Do not call" on any call withdraws all of it (and suppresses the number, as before). Withdrawals are kept.

The rules are enforced twice: by the outbound engine before a step, and by the outreach service at the moment of
sending, so nothing reaches an inbox or the dialer around them.

## AI disclosure

Every AI call opens by saying it is an AI assistant calling for GumaNext, and offers a call back from a person
(EU AI Act art. 50). The dialer gets the instruction at the front of the script and as `aiDisclosure` in the
dossier; a playbook whose AI call script leaves it out is refused.

## API

* `GET /discovery/countries`: countries, their sources and how many rules are reviewed.
* `GET /compliance/contact-rules/{country}`, `PUT /compliance/contact-rules/{country}/{channel}/{subject}` (admins).
* `GET|POST /businesses/{id}/consents`, `POST /businesses/{id}/consents/withdraw`.

## Deploying

`pip install -r requirements/prod.txt` (adds `duckdb`), `alembic upgrade head` (0029), then `python -m app.cli seed`, which adds the suggested rules, unreviewed.

* The API image installs DuckDB's `httpfs` extension at build time (`DUCKDB_EXTENSION_DIR`). Workers need outbound
  HTTPS to `overturemaps-us-west-2.s3.us-west-2.amazonaws.com`, `stac.overturemaps.org` and
  `nominatim.openstreetmap.org`.

## Limits

* Outside Norway, the same business found by two sources is imported once only when name, city and phone all agree.
* Not legal advice; every rule needs a lawyer's check before review.
* GDPR's notice to people whose data came from elsewhere (art. 14) is not sent automatically yet: a sole trader's
  first message must carry it.
* Registers to screen against (Do Not Call Me, Reservasjonsregisteret) are not connected: load their numbers into
  Do-not-contact, as the rule's screening note says, before contacting anyone.
* The dialer's own calling hours still apply; the engine holds AI calls outside the business's local hours in
  Europe, but a dialer pacing in another timezone can still place them late.
