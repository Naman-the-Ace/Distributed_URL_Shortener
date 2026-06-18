"""Opaque cookie sessions and Argon2id password authentication."""

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import Depends, Request
from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.api_errors import APIError
from app.core.config import get_settings
from app.core.database import get_db
from app.models.auth import AuthSession, User
from app.schemas.auth import LoginRequest, RegisterRequest

SESSION_COOKIE = "lattice_session"
_hasher = PasswordHash.recommended()
_DUMMY_HASH = _hasher.hash("dummy-password-for-timing")


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def register(db: Session, payload: RegisterRequest) -> tuple[User, str]:
    user = User(email=str(payload.email), password_hash=_hasher.hash(payload.password))
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise APIError(409, "email_exists", "An account with this email already exists") from None
    token = create_session(db, user)
    db.commit()
    db.refresh(user)
    return user, token


def login(db: Session, payload: LoginRequest) -> tuple[User, str]:
    user = db.scalar(select(User).where(User.email == str(payload.email)))
    valid = _hasher.verify(payload.password, user.password_hash if user else _DUMMY_HASH)
    if not user or not valid:
        raise APIError(401, "invalid_credentials", "Invalid email or password")
    token = create_session(db, user)
    db.commit()
    return user, token


def create_session(db: Session, user: User) -> str:
    raw = secrets.token_urlsafe(32)
    db.add(
        AuthSession(
            token_hash=token_hash(raw),
            user_id=user.id,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=get_settings().SESSION_TTL_HOURS),
        )
    )
    db.flush()
    return raw


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    raw = request.cookies.get(SESSION_COOKIE)
    if not raw:
        raise APIError(401, "authentication_required", "Authentication is required")
    now = datetime.now(timezone.utc)
    user = db.scalar(
        select(User)
        .join(AuthSession, AuthSession.user_id == User.id)
        .where(AuthSession.token_hash == token_hash(raw), AuthSession.expires_at > now)
    )
    if not user:
        raise APIError(401, "session_expired", "Session is invalid or expired")
    return user


def set_cookie(request: Request, response, token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=settings.SESSION_TTL_HOURS * 3600,
        httponly=True,
        secure=settings.SESSION_COOKIE_SECURE,
        samesite="lax",
        path="/",
    )


def logout(db: Session, request: Request) -> None:
    raw = request.cookies.get(SESSION_COOKIE)
    if raw:
        session = db.get(AuthSession, token_hash(raw))
        if session:
            db.delete(session)
            db.commit()
