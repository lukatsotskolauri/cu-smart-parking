"""Signed tokens (JWT, HS256).

Login and QR tokens have different audiences, so a photographed QR code can never be used to
log in as its owner.
"""

from datetime import timedelta
from typing import Annotated, Any

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.clock import system_now
from app.core.config import get_settings
from app.core.db import get_session
from app.core.errors import AppError, ErrorKey
from app.models import User, UserRole

ALGORITHM = "HS256"
ACCESS_AUDIENCE = "cu-parking:access"
QR_AUDIENCE = "cu-parking:qr"

_bearer = HTTPBearer(auto_error=False, description="Token from POST /api/auth/dev-login")


def _decode(token: str, audience: str) -> dict[str, Any] | None:
    try:
        return jwt.decode(
            token,
            get_settings().jwt_secret,
            algorithms=[ALGORITHM],
            audience=audience,
            options={"require": ["sub", "aud"]},
        )
    except jwt.InvalidTokenError:
        return None


def create_access_token(user_id: int) -> str:
    settings = get_settings()
    now = system_now()
    claims = {
        "sub": str(user_id),
        "aud": ACCESS_AUDIENCE,
        "iat": now,
        "exp": now + timedelta(hours=settings.access_token_hours),
    }
    return jwt.encode(claims, settings.jwt_secret, algorithm=ALGORITHM)


def create_qr_token(booking_id: int) -> str:
    """No expiry: the status and times of the booking decide whether it can be used."""
    claims = {"sub": str(booking_id), "aud": QR_AUDIENCE}
    return jwt.encode(claims, get_settings().jwt_secret, algorithm=ALGORITHM)


def is_valid_qr_token(token: str, booking_id: int) -> bool:
    claims = _decode(token, QR_AUDIENCE)
    return claims is not None and claims["sub"] == str(booking_id)


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    session: Annotated[Session, Depends(get_session)],
) -> User:
    claims = _decode(credentials.credentials, ACCESS_AUDIENCE) if credentials else None
    user = session.get(User, int(claims["sub"])) if claims else None
    if user is None:
        raise AppError(401, ErrorKey.NOT_AUTHENTICATED)
    return user


def get_optional_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    session: Annotated[Session, Depends(get_session)],
) -> User | None:
    """None without a token; a bad token is still an error."""
    return get_current_user(credentials, session) if credentials else None


OptionalUser = Annotated[User | None, Depends(get_optional_user)]
CurrentUser = Annotated[User, Depends(get_current_user)]


def get_admin(user: CurrentUser) -> User:
    if user.role != UserRole.ADMIN:
        raise AppError(403, ErrorKey.ADMIN_ONLY)
    return user


AdminUser = Annotated[User, Depends(get_admin)]
