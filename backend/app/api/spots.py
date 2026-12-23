from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import AwareDatetime, BaseModel
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.core.errors import AppError, ErrorKey, error_responses
from app.core.explanation import Explanation
from app.core.security import CurrentUser
from app.datasources import DataSource, get_data_source
from app.services.alternatives import nearest_free_spot

router = APIRouter(prefix="/spots", tags=["spots"], responses=error_responses(401))


class AlternativeOut(BaseModel):
    spot_id: int
    spot_code: str
    distance_m: float
    explanation: Explanation


@router.get(
    "/{spot_id}/alternative", response_model=AlternativeOut, responses=error_responses(404, 422)
)
def alternative(
    spot_id: int,
    start: AwareDatetime,
    end: AwareDatetime,
    user: CurrentUser,
    session: Annotated[Session, Depends(get_session)],
    source: Annotated[DataSource, Depends(get_data_source)],
) -> AlternativeOut:
    """The nearest other spot this user can book for [start, end)."""
    if end <= start:
        raise AppError(422, ErrorKey.END_BEFORE_START)
    found = nearest_free_spot(session, source, user, spot_id, start, end)
    return AlternativeOut(
        spot_id=found.spot.id,
        spot_code=found.spot.code,
        distance_m=found.distance_m,
        explanation=found.explanation,
    )
