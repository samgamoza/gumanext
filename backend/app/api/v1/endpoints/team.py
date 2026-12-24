"""Staff logins: the owner invites and removes people; the invited person sets up a login."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Request, status

from app.api.deps import AppSettings, CustomerUser, DbSession, actor_for, client_ip, human_only
from app.core.rate_limit import get_rate_limiter
from app.models import BusinessMember
from app.schemas.auth import TokenPair
from app.schemas.team import InvitationAccept, InvitationRead, InvitationToken, InviteCreate, MemberRead, TeamRead
from app.services.customer_service import CustomerService
from app.services.team_service import TeamService

router = APIRouter(prefix="/customer/team", tags=["Customer Portal: Team"], dependencies=[Depends(human_only)])
invitations = APIRouter(prefix="/auth/invitations", tags=["Authentication"])


@router.get("", response_model=TeamRead, summary="Who can sign in to this business (owner only)")
def team(user: CustomerUser, db: DbSession, settings: AppSettings) -> TeamRead:
    customer = CustomerService(db, settings).for_user(user)
    service = TeamService(db, settings)
    return TeamRead(seats=service.seats(customer.business_id),
                    members=[MemberRead.model_validate(m) for m in service.members(customer.business_id)])


@router.post("", response_model=MemberRead, status_code=status.HTTP_201_CREATED,
             summary="Invite someone by email, or send their invitation again (owner only)")
def invite(body: InviteCreate, request: Request, user: CustomerUser, db: DbSession,
           settings: AppSettings) -> BusinessMember:
    customer = CustomerService(db, settings).for_user(user)
    get_rate_limiter().check("team-invite", str(customer.business_id), 10)
    return TeamService(db, settings).invite(customer, body.name, body.email, actor_for(request, user))


@router.delete("/{member_id}", status_code=status.HTTP_204_NO_CONTENT, summary="End someone's access (owner only)")
def remove(member_id: uuid.UUID, request: Request, user: CustomerUser, db: DbSession, settings: AppSettings) -> None:
    customer = CustomerService(db, settings).for_user(user)
    TeamService(db, settings).remove(customer, member_id, actor_for(request, user))


@invitations.post("/lookup", response_model=InvitationRead, summary="Who an invitation is from")
def lookup(body: InvitationToken, request: Request, db: DbSession, settings: AppSettings) -> dict:
    get_rate_limiter().check("invitation", client_ip(request) or "unknown", 20, window_seconds=900)
    return TeamService(db, settings).invitation(body.token)


@invitations.post("/accept", response_model=TokenPair, summary="Accept an invitation and sign in")
def accept(body: InvitationAccept, request: Request, db: DbSession, settings: AppSettings) -> TokenPair:
    get_rate_limiter().check("invitation", client_ip(request) or "unknown", 20, window_seconds=900)
    return TeamService(db, settings).accept(body.token, body.password, actor_for(request))
