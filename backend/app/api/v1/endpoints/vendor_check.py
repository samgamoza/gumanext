"""Judge a data vendor's sample file against Overture before paying for anything.

Three stateless steps, so the page can show progress and nothing of the vendor's is ever stored: read the file, check
one city at a time, then sum up.
"""

from __future__ import annotations

from dataclasses import asdict
from typing import Annotated, Any, Literal

from fastapi import APIRouter, File, Form, UploadFile
from pydantic import BaseModel, Field

from app.api.deps import AppSettings, Staff
from app.core.exceptions import ValidationFailedError
from app.core.rate_limit import get_rate_limiter
from app.domains.business_discovery.vendor_check import MAX_ROWS, SampleError, SampleRow, read_sample, summarize
from app.domains.geo.countries import UnknownCountryError, get_country
from app.services.vendor_check_service import check_city

router = APIRouter(prefix="/discovery/vendor-check", tags=["Discovery"])

MAX_BYTES = 2 * 1024 * 1024
CITIES_PER_HOUR = 120  # each one reads a slice of a public dataset

Comparison = Literal["same", "different", "vendor_only", "overture_only", "neither"]


class RowIO(BaseModel):
    line: int
    name: str = Field(min_length=1, max_length=255)
    place: str | None = Field(None, max_length=200)
    postcode: str | None = Field(None, max_length=16)
    phone: str | None = Field(None, max_length=32)
    email: str | None = Field(None, max_length=320)
    website: str | None = Field(None, max_length=500)
    problems: list[str] = Field(default_factory=list, max_length=4)


class CityGroup(BaseModel):
    city: str
    rows: int


class SampleRead(BaseModel):
    rows: list[RowIO]
    columns: dict[str, str]
    cities: list[CityGroup]  # most businesses first
    without_city: int
    skipped: int
    duplicates: int
    truncated: bool


class CityCheck(BaseModel):
    country: str = Field(min_length=2, max_length=2)
    city: str = Field(min_length=1, max_length=200)
    rows: list[RowIO] = Field(min_length=1, max_length=MAX_ROWS)


class RowResult(BaseModel):
    line: int
    name: str
    place: str | None
    status: Literal["found", "new", "unchecked"]
    reason: str | None = None
    overture_name: str | None = None
    phone: Comparison | None = None
    email: Comparison | None = None
    vendor_phone: str | None = None
    overture_phone: str | None = None
    vendor_email: str | None = None
    overture_email: str | None = None
    problems: list[str] = Field(default_factory=list)
    adds: bool


class CityResult(BaseModel):
    results: list[RowResult]
    coverage: dict[str, int] | None


class SummaryRequest(BaseModel):
    results: list[RowResult] = Field(min_length=1, max_length=MAX_ROWS)
    price_per_record: float | None = Field(None, gt=0, le=10_000)


def _country(code: str) -> str:
    try:
        return get_country(code).code
    except UnknownCountryError as exc:
        raise ValidationFailedError(str(exc)) from exc


@router.post("/sample", response_model=SampleRead, summary="Read a vendor's sample CSV")
async def sample(_: Staff, file: Annotated[UploadFile, File()], country: Annotated[str, Form()]) -> SampleRead:
    data = await file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValidationFailedError(f"The file is over 2 MB. A sample of up to {MAX_ROWS} businesses is enough.")
    try:
        read = read_sample(data, _country(country))
    except SampleError as exc:
        raise ValidationFailedError(str(exc)) from exc
    cities: dict[str, int] = {}
    for row in read.rows:
        if row.place:
            cities[row.place] = cities.get(row.place, 0) + 1
    return SampleRead(rows=[RowIO(**asdict(r)) for r in read.rows], columns=read.columns,
                      cities=[CityGroup(city=c, rows=n) for c, n in sorted(cities.items(), key=lambda i: -i[1])],
                      without_city=sum(1 for r in read.rows if not r.place), skipped=read.skipped,
                      duplicates=read.duplicates, truncated=read.truncated)


@router.post("/city", response_model=CityResult, summary="Compare one city's businesses with Overture")
def city(body: CityCheck, user: Staff, settings: AppSettings) -> dict[str, Any]:
    get_rate_limiter().check("vendor-check", str(user.id), CITIES_PER_HOUR)
    rows = [SampleRow(**{**r.model_dump(), "problems": tuple(r.problems)}) for r in body.rows]
    return check_city(settings, _country(body.country), body.city, rows)


@router.post("/summary", summary="Score the whole sample")
def summary(body: SummaryRequest, _: Staff) -> dict[str, Any]:
    return summarize([r.model_dump() for r in body.results], body.price_per_record)
