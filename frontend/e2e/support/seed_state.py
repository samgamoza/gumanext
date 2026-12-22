"""Prepare the seeded stack for the tests and record what they need to know about it.

Run by start-api.mjs:    python seed_state.py <state.json> <staff email> <staff password>

For every draft website:
  * the business gets a mobile number and an email of its own. A private draft publishes at claim only when
    the claimant proves the contact on record, so the tests must know it; anyone else goes to manual review.
  * a private claim link is issued.
The last draft is published without a claim, so there is one public, unclaimed site to look up by address.
"""

import json
import sys
from pathlib import Path

from sqlalchemy import select

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models import Business, Website
from app.services.claim_link_service import ClaimLinkService
from app.services.publishing_service import PublishingService
from app.services.support import SYSTEM

NEEDED = 9
out, staff_email, staff_password = sys.argv[1:4]

with SessionLocal() as db:
    settings = get_settings()
    links = ClaimLinkService(db, settings)
    rows = db.execute(
        select(Website, Business).join(Business, Business.id == Website.business_id).order_by(Website.subdomain)
    ).all()
    if len(rows) < NEEDED:
        sys.exit(f"expected at least {NEEDED} draft websites to test with, found {len(rows)}")

    drafts = []
    for index, (website, business) in enumerate(rows):
        local = f"0917555{index:04d}"               # a Philippine mobile number; nothing is ever sent to it
        business.phone = "63" + local[1:]           # stored the way the app normalizes numbers
        business.email = f"owner-{index}@e2e.gumanext.dev"
        _, token = links.issue(website)
        drafts.append({"subdomain": website.subdomain, "business_name": business.name, "token": token,
                       "phone": local, "email": business.email})

    published_site, _ = rows[-1]
    PublishingService(db, settings).publish(published_site, SYSTEM)
    db.commit()

state = {"staff": {"email": staff_email, "password": staff_password}, "drafts": drafts[:-1], "published": drafts[-1]}
Path(out).write_text(json.dumps(state, indent=2), encoding="utf-8")
print(f"e2e stack: {len(drafts) - 1} private drafts with claim links, 1 published site")
