from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Request
from fastapi.security import OAuth2PasswordRequestForm

from app.api.deps import CurrentUser, DbSession, actor_for, client_ip, human_only
from app.core.config import get_settings
from app.core.rate_limit import get_rate_limiter
from app.models import User
from app.schemas.auth import (
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    RefreshRequest,
    ResetPasswordRequest,
    TokenPair,
    UserRead,
)
from app.schemas.common import Message
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _login(db, request: Request, email: str, password: str) -> TokenPair:
    get_rate_limiter().check("login", client_ip(request) or "unknown",
                             get_settings().login_rate_limit_per_quarter_hour, window_seconds=900)
    return AuthService(db).authenticate(email, password, actor_for(request))


@router.post("/login", response_model=TokenPair, summary="Log in with email and password")
def login(body: LoginRequest, request: Request, db: DbSession) -> TokenPair:
    return _login(db, request, body.email, body.password)


@router.post("/token", response_model=TokenPair, summary="OAuth2 password flow (Swagger UI)")
def token(form: Annotated[OAuth2PasswordRequestForm, Depends()], request: Request, db: DbSession) -> TokenPair:
    return _login(db, request, form.username, form.password)


@router.post("/refresh", response_model=TokenPair)
def refresh(body: RefreshRequest, db: DbSession) -> TokenPair:
    return AuthService(db).refresh(body.refresh_token)


@router.post("/forgot-password", response_model=Message, summary="Send a link to choose a new password")
def forgot_password(body: ForgotPasswordRequest, request: Request, background: BackgroundTasks,
                    db: DbSession) -> Message:
    """The answer is the same whether or not the account exists."""
    limiter = get_rate_limiter()
    limiter.check("forgot-ip", client_ip(request) or "unknown", 10)
    limiter.check("forgot-account", body.email.strip().lower(), 3)
    send = AuthService(db).request_reset(body.email, actor_for(request))
    if send is not None:
        background.add_task(send)
    return Message(message="If that account exists, a link to choose a new password is on its way.")


@router.post("/reset-password", response_model=TokenPair,
             summary="Choose a new password with an emailed or texted link")
def reset_password(body: ResetPasswordRequest, request: Request, db: DbSession) -> TokenPair:
    get_rate_limiter().check("reset", client_ip(request) or "unknown", 20, window_seconds=900)
    return AuthService(db).reset_password(body.token, body.new_password, actor_for(request))


@router.get("/me", response_model=UserRead)
def me(user: CurrentUser) -> User:
    return user


@router.post("/change-password", response_model=Message, dependencies=[Depends(human_only)])
def change_password(body: ChangePasswordRequest, request: Request, user: CurrentUser, db: DbSession) -> Message:
    AuthService(db).change_password(user, body.current_password, body.new_password, actor_for(request, user))
    return Message(message="Password updated")
