from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.core.errors import AppError, ErrorKey, error_responses
from app.core.security import CurrentUser, create_access_token, verify_password
from app.models import User, UserRole

router = APIRouter(prefix="/auth", tags=["auth"])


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
    email: str = Field(max_length=254)
    password: str = Field(max_length=100)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


@router.get("/me", response_model=UserOut, responses=error_responses(401))
def me(user: CurrentUser) -> User:
    return user


@router.post("/login", response_model=TokenResponse, responses=error_responses(401))
def login(body: LoginRequest, session: Annotated[Session, Depends(get_session)]) -> TokenResponse:
    user = session.scalar(select(User).where(User.email == body.email.strip().lower()))
    if user is None or not verify_password(body.password, user.password_hash):
        raise AppError(401, ErrorKey.INVALID_CREDENTIALS)
    return TokenResponse(
        access_token=create_access_token(user.id), user=UserOut.model_validate(user)
    )
