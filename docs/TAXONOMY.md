# Business taxonomy and classification

Sellers say what their business does in their own words. GumaNext finds its category, asks one question when the
words leave it open, and builds the website that category needs. Sellers never see an industry code or a long
dropdown.

## What was there before (audit, December 2026)

| Area | Before | Now |
|---|---|---|
| Classification | `industry_catalog.classify()`: about 130 English keywords across 13 industries, name-only | One taxonomy (107 categories, about 1,200 English, Filipino and regional terms) behind every path; `classify()` is a thin wrapper over it |
| Seller onboarding (`/get-started`) | A 14-item dropdown | Describe the business, answer one question if needed, or search or browse; confirm and edit |
| What a business is | `business_profiles.industry` only | Plus `business_classifications` (primary and up to 3 secondary categories, suggested or confirmed), `business_offerings`, `business_attributes` |
| Website | Template chosen by industry; fixed page names | Same templates; a confirmed category renames and orders pages ("Menu", "Rooms and rates") |
| AI | Local OpenAI-compatible client (`app/agents/llm_client.py`), used for copy | Same client, optionally re-ranks categories the rules already found; never required |
| Official codes | None | Tables and importers for PSIC, ISIC, NAICS, UK SIC, NACE, ANZSIC; ISIC Rev. 5 structure imported (local preview database); no category mappings yet |

**What stays the same.** The 13 site-factory industries in `industry_catalog.py` still supply each site's copy,
template and photographs. Each taxonomy category points at one of them (`industry_key`), so a bakery borrows the
restaurant industry's template while its pages, label and services are a bakery's. Existing businesses keep their
industry, profile and site. Seeding gives each one a *suggested* category inside its current industry and changes
nothing else.

**Differences from the brief, and why.**

* *Find my business by name or address* is not a public search of our records. The self-serve form is deliberately
  built so it can't reveal which businesses we hold (`site_request_service.py`); a public name search would undo
  that. The engine reads the business name, and staff can classify any business. Reading a seller's own website or
  social pages is not built yet.
* *Sales channels* live in `business_attributes` (`key = sales_channel`) next to business model, customer segment
  and service area, not in their own table. All four have the same shape.
* *Taxonomy versioning* is per category: `revision` goes up on every staff edit, the audit log keeps the before and
  after, and each classification stores the category's key, name and revision as they were. Categories are never
  deleted, only switched off, so old records always point at a real row.
* *Semantic search* is not used. Terms, Filipino and regional words, plurals and near spellings cover the
  examples; vector search would need an embedding service this stack doesn't run yet.

## How a description is classified

`app/domains/taxonomy/`, pure code, tested without a database:

1. **Extract** (`index.py`, `classifier.py`): find taxonomy terms in the text, longest phrase first ("car wash" is one
   match, not "car" plus "wash"); near spellings count for less ("resturant"). How the business *operates* (online,
   delivery, wholesale, home-based) is detected separately and stored as attributes: it never picks the category.
   "Online seller" alone has no category; the seller is asked what they sell.
2. **Retrieve**: score categories from the terms and from answers to earlier questions. Broad words ("shop",
   "clinic", "repair shop") count half.
3. **Reason (optional)**: with `AI_ENABLED`, when the rules aren't sure, the model chooses among the categories the
   rules found, from a list. Contact details are removed first and the seller's text is fenced off as data. An
   answer outside the list, bad JSON or a timeout is ignored. If the model disagrees with the rules, the seller is
   shown the choice.
4. **Validate**: only active categories that exist in the database come back.
5. **Confidence**: `CLASSIFICATION_HIGH_CONFIDENCE` (0.75) and above, the seller confirms one answer. Down to
   `CLASSIFICATION_MEDIUM_CONFIDENCE` (0.55), alternatives are shown. Below that, or when two categories tie, the
   engine asks the one question (`category_questions`) that best separates the candidates.
6. **Recommend** (`site_plan.py`): the category's pages and features. Features that exist (menu, booking, quote and
   bulk-order requests) are marked available; property listings and an online shop are shown as coming later.

Offerings (products and services) come only from the seller's own words, and only phrases that hold a word the
taxonomy knows and don't name the business itself. Nothing is invented.

### Measuring it

`python -m app.cli taxonomy-eval` runs `classification_examples.json` (106 labeled descriptions, Philippine and
international, Filipino, misspelt, plus 4 deliberately vague ones). Current result: 106 of 106 right first time,
all within the top three shown, no wrong answer marked high-confidence, and the right question for all 4 vague
ones. A test fails if top-1 drops below 95%. Every time a seller picks something other than the suggestion, a
`classification_feedback` row records it; the staff screen lists them, and the useful ones belong in the examples
file.

## Data

Migration `0025` adds only new tables. Nothing existing is altered.

| Table | Holds |
|---|---|
| `taxonomy_nodes` | Categories: key, parent, canonical and seller-facing names, description, examples, `industry_key`, own services, countries, active, revision |
| `taxonomy_aliases` | Terms (normalized), kind (`term`, `broad`, `local`), language, country |
| `taxonomy_localizations` | Seller-facing names per language and country |
| `taxonomy_classification_codes` | Official codes exactly as published: system, revision, code, title, level, parent, effective dates, source |
| `taxonomy_code_mappings` | Category ↔ code, many-to-many, with relation (`exact`, `broader`, `narrower`, `related`) |
| `category_template_mappings` | A category's page plan and features; children without one use their parent's |
| `category_questions` | Clarifying questions and which categories each option points to |
| `classification_runs` | Each classification: input (contact details removed), candidates, result, tier, engine |
| `business_classifications` | A business's primary and secondary categories, with status, source and snapshot of the category |
| `business_offerings`, `business_attributes` | Products and services; sales channel, model, customers, service area |
| `classification_feedback` | Where sellers or staff chose differently, or reported that nothing fits |

## API

| Method and path | Who | |
|---|---|---|
| `POST /api/v1/classification/analyze` | anyone (60/hour per IP) | Description → categories, question, offerings, website plan |
| `POST /api/v1/classification/clarify` | anyone | Answer the question, classify again |
| `GET /api/v1/taxonomy/categories?parent=&country=` | anyone | Browse one level |
| `GET /api/v1/taxonomy/search?q=&country=` | anyone | Search by any term |
| `GET /api/v1/taxonomy/categories/{key}` | anyone | One category and its website plan |
| `GET`, `PATCH /api/v1/customer/classification` | the owner | See and correct their business |
| `POST /api/v1/customer/classification/feedback` | the owner | "None of these fit" |
| `GET`, `PATCH /api/v1/businesses/{id}/classification` | staff | Same, for any business |
| `/api/v1/admin/taxonomy/...` | staff read, admins edit | Overview, categories, terms, page plans, questions, feedback |

`POST /api/v1/public/site-requests` now takes `category_key` (plus `secondary_keys`, `description`,
`classification_run_id`, `offerings`). The old `industry` field still works. `country` is required: a two-letter code
from `GET /api/v1/public/countries`, which leaves out the Philippines.

## Staff screen

**Admin → Business types** (`/admin/taxonomy`): counts and accuracy; every category with its terms, page titles,
site industry and official codes; switch categories off and on; add and remove terms; the list of corrections.
Every change is audited, and search uses it immediately.

## Official classifications

GumaNext's taxonomy is its own. Official codes are imported from their publishers' files and never written from
memory or by a model. Import is all or nothing.

```bash
python -m app.cli taxonomy-import-codes --system ISIC --revision 5 --file isic5.csv \
    --source "UN Statistics Division, ISIC Rev. 5, downloaded 2026-12-21" --dry-run   # check first
python -m app.cli taxonomy-import-codes --system ISIC --revision 5 --file isic5.csv --source "..."
python -m app.cli taxonomy-import-mappings --file mappings.csv   # category,system,revision,code[,relation,note]
```

The codes file needs `code,title` columns and may have `level,parent_code`. Convert the publisher's file to that
shape without changing codes or titles. Each revision is kept separately, so importing ISIC Rev. 5 never touches
Rev. 4.

### ISIC Rev. 5

The structure file is `ISIC_Rev_5_english_structure.csv`, linked as "Structure" from
<https://unstats.un.org/unsd/classifications/Econ/ISIC> and served from the UN's file host. The copy imported on
2026-12-21 is 45,481 bytes (sha256 `fc408f57bd3a4f33c35a4f384ec0010283dd72774892c8d48ae1330a8caeb57f`). It has
two columns, code and title, and is encoded as Windows-1252. `scripts/convert_isic_structure.py` turns it into the
importer's shape. It copies codes and titles as published, and takes each code's level and parent from its shape
(letter = section, then 2, 3 and 4 digits = division, group and class). Its only change to the text is turning
non-breaking spaces into ordinary spaces; it stops on any row that doesn't fit.

```bash
python -I scripts/convert_isic_structure.py ISIC_Rev_5_english_structure.csv isic5.csv
cd backend && python -m app.cli taxonomy-import-codes --system ISIC --revision 5 --file ../isic5.csv \
    --source "UNSD ISIC_Rev_5_english_structure.csv, unstats.un.org/unsd/classifications/Econ/ISIC, downloaded YYYY-MM-DD"
```

Repeat these steps on each environment's database. The codes live in the database, not in this repository.

**Status:**
- **ISIC Rev. 5 structure:** imported into the local preview database. It has 830 codes: 22 sections, 87
  divisions, 258 groups and 463 classes, all at the levels the UN publishes. Only English titles were imported;
  the explanatory notes were not.
- **Category mappings:** drafted, not imported. `backend/app/domains/taxonomy/mappings/isic5_draft.csv` has 157
  links for 91 business types. The review sheet with ISIC titles is [ISIC5_MAPPING_REVIEW.md](ISIC5_MAPPING_REVIEW.md).
  It passes the importer's dry run.
  - The links were checked against the UN's explanatory notes, `ISIC5_Exp_Notes_2026-11-03.xlsx` from the same
    page (279,941 bytes, sha256 `9fb404eb884b4d2dbd89636d44b82c20d1ef374fd4d02df25924c3fc3feee52d`).
  - Four links are the closest match only, because the notes never name the activity: water refilling,
    remittance, SaaS and event venues.
  - Staff review the links before running
    `taxonomy-import-mappings --file app/domains/taxonomy/mappings/isic5_draft.csv`.
  - The notes themselves are not stored in the database.
- **PSIC:** not imported. Get the current edition from the Philippine Statistics Authority and confirm its revision
  name there before using it as `--revision`.
- **Other systems:** none imported. Nothing claims coverage for a system that hasn't been imported.

## Deploying

1. `alembic upgrade head` (adds the tables).
2. `python -m app.cli seed` (or `taxonomy-seed`): loads the taxonomy and links existing businesses. Safe to repeat;
   it never overwrites a category staff have edited.
3. `python -m app.cli taxonomy-eval` to see accuracy on the deployed taxonomy.
4. Optional: `CLASSIFICATION_HIGH_CONFIDENCE`, `CLASSIFICATION_MEDIUM_CONFIDENCE`, and `AI_ENABLED` for AI re-ranking.

If the taxonomy hasn't been seeded, classification still works from the seed file, and the first site request that
names a category seeds it.

## Limits

* The taxonomy is about 100 categories, weighted toward Philippine small businesses. It grows through the staff
  screen and the seed file; categories outside it land in "Something else" for staff.
* Accuracy is measured on examples written while building it, not yet on real sellers. The feedback table is where
  the real measure will come from.
* Page plans can rename, order and leave out the pages templates already have. New page types (property listings,
  online shop, pricing tables) need new template sections first.
* Only categories an owner or staff *confirmed* change a site's pages. Name-only guesses on discovered businesses
  keep the template's pages.
* The owner portal has the API to correct a classification, but no screen for it yet.
