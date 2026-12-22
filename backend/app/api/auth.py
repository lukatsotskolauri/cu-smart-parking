from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.core.errors import AppError, ErrorKey, error_responses
from app.core.security import CurrentUser, create_access_token
from app.models import User, UserRole

router = APIRouter(prefix="/auth", tags=["auth"])
#: Login without a password. Mounted only when APP_ENV=dev (see app.main).
dev_router = APIRouter(prefix="/auth", tags=["auth (dev only)"])


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    email: str
    role: UserRole
    plate_number: str
    trust_score: int
    is_vip_member: bool


class LoginRequest(BaseModel):
    user_id: int


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


@router.get("/me", response_model=UserOut, responses=error_responses(401))
def me(user: CurrentUser) -> User:
    return user


@dev_router.get("/dev-users", response_model=list[UserOut])
def list_dev_users(
    session: Annotated[Session, Depends(get_session)],
    role: UserRole | None = None,
    q: Annotated[str, Query(max_length=100, description="Part of a name, email or plate")] = "",
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
) -> list[User]:
    """Users to choose from on the demo login screen."""
    query = select(User).order_by(User.id).limit(limit)
    if role is not None:
        query = query.where(User.role == role)
    if q.strip():
        text = q.strip()
        columns = (User.full_name, User.email, User.plate_number)
        query = query.where(or_(*(c.icontains(text, autoescape=True) for c in columns)))
    return list(session.scalars(query))


@dev_router.post("/dev-login", response_model=TokenResponse, responses=error_responses(404))
def dev_login(
    body: LoginRequest, session: Annotated[Session, Depends(get_session)]
) -> TokenResponse:
    """Log in as any user, without a password."""
    user = session.get(User, body.user_id)
    if user is None:
        raise AppError(404, ErrorKey.USER_NOT_FOUND)
    return TokenResponse(
        access_token=create_access_token(user.id), user=UserOut.model_validate(user)
    )
