from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field

from app.schemas.common import ORMModel


class MemberRead(ORMModel):
    id: uuid.UUID
    name: str
    email: str
    accepted_at: datetime | None
    expires_at: datetime | None  # of an invitation not accepted yet


class TeamRead(BaseModel):
    seats: int  # people besides the owner that the plan includes
    members: list[MemberRead]


class InviteCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    email: EmailStr


class InvitationRead(BaseModel):
    business_name: str
    name: str
    email: str
    has_account: bool


class InvitationToken(BaseModel):
    token: str = Field(min_length=10, max_length=200)


class InvitationAccept(InvitationToken):
    password: str = Field(min_length=1, max_length=200)
