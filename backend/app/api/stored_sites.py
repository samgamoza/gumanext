"""Published sites, read from storage and served at /sites/<subdomain>/ (SERVE_STORED_SITES, docs/STAGING_VERCEL.md).

For a host with no web server for sites. Give them their own hostname there: a site is an owner's content and must
not share an origin with the portal, which keeps sign-ins in the browser's storage.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import RedirectResponse, Response

from app.domains.publishing.storage import content_type
from app.domains.publishing.subdomain import SUBDOMAIN_RE
from app.services.providers import providers

router = APIRouter(prefix="/sites", include_in_schema=False)


@router.api_route("/{subdomain}", methods=["GET", "HEAD"])
def site_root(subdomain: str) -> Response:
    if not SUBDOMAIN_RE.match(subdomain):
        raise HTTPException(404)
    return RedirectResponse(f"/sites/{subdomain}/")


@router.api_route("/{subdomain}/{path:path}", methods=["GET", "HEAD"])
def site_file(subdomain: str, path: str) -> Response:
    # The subdomain pattern also keeps _releases/ (old versions), _d/ and _assets/ out of reach.
    if not SUBDOMAIN_RE.match(subdomain) or path.startswith("/") or "/." in f"/{path}":
        raise HTTPException(404)
    key = f"{path}index.html" if not path or path.endswith("/") else path
    data = providers.storage.read_live(subdomain, key)
    if data is None:
        if key == path and providers.storage.read_live(subdomain, f"{path}/index.html") is not None:
            return RedirectResponse(f"/sites/{subdomain}/{path}/")
        raise HTTPException(404)
    # Short and private: a site that is taken down must be gone for everyone within the minute.
    return Response(data, media_type=content_type(key), headers={"Cache-Control": "private, max-age=60"})
