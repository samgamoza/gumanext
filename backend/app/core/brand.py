"""The product's public name, in one place.

Everything an owner reads (pages, texts, emails, the banner on generated sites) takes the name from here, so a
rename is one setting (`BRAND_NAME`), not a search through the code. Message templates that staff can edit
(outreach sequences, playbooks) use the `{{ brand }}` variable instead, filled in when a message is sent.

Site addresses are a separate setting, `PUBLIC_SITE_DOMAIN`: the name and the domain can change independently.
The staff console and internal identifiers keep their own name.
"""

from __future__ import annotations

from app.core.config import get_settings

BRAND: str = get_settings().brand_name
TAGLINE: str = get_settings().brand_tagline
