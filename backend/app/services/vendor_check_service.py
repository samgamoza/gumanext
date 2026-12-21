"""Looks a vendor sample's businesses up in Overture, one city at a time (app.domains.business_discovery.vendor_check).

Nothing is stored: a trial file is rarely licensed for keeping, so the rows travel with each request and are gone
after it. One city is read at a time per process, because a read holds a whole city in memory.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Any, Protocol

import httpx

from app.core.config import Settings
from app.core.exceptions import ConflictError
from app.domains.business_discovery.providers.base import DiscoveryError
from app.domains.business_discovery.providers.overture import OvertureDiscoveryProvider
from app.domains.business_discovery.vendor_check import SampleRow, find_place, judge, site, tokens, unchecked

http_client_factory: Callable[[], httpx.Client] = lambda: httpx.Client(timeout=40.0)  # noqa: E731
WAIT_FOR_TURN_SECONDS = 60.0
_turn = threading.Lock()


class CitySource(Protocol):
    def open_city(self, city: str, country: str) -> None: ...

    def lookalikes(self, phones: list[str], sites: list[str], words: list[str]) -> list[dict[str, Any]]: ...

    def coverage(self) -> dict[str, int]: ...


def source_for(client: httpx.Client, settings: Settings) -> CitySource:
    return OvertureDiscoveryProvider(client, user_agent=settings.discovery_user_agent,
                                     extension_dir=settings.duckdb_extension_dir)


def check_city(settings: Settings, country: str, city: str, rows: list[SampleRow]) -> dict[str, Any]:
    """Each row's result, and how much of the city Overture can already reach."""
    if not _turn.acquire(timeout=WAIT_FOR_TURN_SECONDS):
        raise ConflictError("Another vendor check is running. Try again in a minute.", code="vendor_check_busy")
    try:
        with http_client_factory() as client:
            source = source_for(client, settings)
            try:
                source.open_city(city, country)
                # The longest word of a name is its most telling one; the exact comparison follows in Python.
                words = {max(tokens(r.name), key=len) for r in rows if tokens(r.name)}
                places = source.lookalikes([r.phone for r in rows if r.phone],
                                           [s for s in (site(r.website) for r in rows) if s], sorted(words))
                coverage = source.coverage()
            except DiscoveryError as exc:
                return {"results": [unchecked(r, str(exc)[:300]) for r in rows], "coverage": None}
    finally:
        _turn.release()
    return {"results": [judge(r, find_place(r, places, country), country) for r in rows], "coverage": coverage}
