"""The metrics of the trained models, and the clusters of drivers.

AI area: Machine Learning
"""

from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.core.errors import error_responses
from app.core.explanation import Explanation
from app.core.security import OptionalUser
from app.services import ml_store

router = APIRouter(prefix="/ml", tags=["machine learning"])


class Mae(BaseModel):
    mae: float
    mae_day_hours: float = Field(description="Only 08:00 to 20:00")


class ComparedMae(Mae):
    mae_by_hours_ahead: list[float]


class MetricsOut(BaseModel):
    trained_at: datetime
    trained_until: datetime = Field(description="The models learned from the hours before it")
    test_from: datetime
    test_until: datetime
    regression: dict[str, dict[str, Mae]] = Field(
        description="By target (occupancy as a share, revenue in GEL), then by model; "
        "`average` always predicts the mean of the training hours"
    )
    comparison: dict[str, ComparedMae] = Field(
        description="Occupancy 1 to 6 hours ahead on the same forecasts; `persistence` keeps the "
        "occupancy of the last hour"
    )
    windows: int
    lstm_weights: int
    lstm_epochs: int
    seconds: dict[str, float]
    explanation: Explanation


@router.get("/metrics", response_model=MetricsOut, responses=error_responses(503))
def metrics() -> MetricsOut:
    data = ml_store.load().metadata
    comparison = data["lstm"]["comparison"]
    models = comparison["models"]
    best = min(("linear", "boosting", "lstm"), key=lambda name: models[name]["mae"])
    names = {
        "linear": ("ლინეარული რეგრესია", "linear regression"),
        "boosting": ("გრადიენტული ბუსტინგი", "gradient boosting"),
        "lstm": ("LSTM", "the LSTM"),
    }
    lstm, boosting = models["lstm"]["mae"] * 100, models["boosting"]["mae"] * 100
    return MetricsOut(
        trained_at=data["trained_at"],
        trained_until=data["trained_until"],
        test_from=data["test_from"],
        test_until=data["test_until"],
        regression=data["regression"],
        comparison=models,
        windows=comparison["windows"],
        lstm_weights=data["lstm"]["weights"],
        lstm_epochs=data["lstm"]["epochs"],
        seconds=data["seconds"],
        explanation=Explanation(
            ka=f"გამოცდის კვირებში, 1–6 საათით ადრე, ყველაზე ზუსტი იყო {names[best][0]}. "
            f"LSTM საშუალოდ {lstm:.1f}, გრადიენტული ბუსტინგი {boosting:.1f} პროცენტული "
            f"პუნქტით ცდებოდა.",
            en=f"On the held-out weeks, 1 to 6 hours ahead, {names[best][1]} was the most "
            f"accurate. The LSTM was off by {lstm:.1f} percentage points on average, gradient "
            f"boosting by {boosting:.1f}.",
        ),
    )


class Text(BaseModel):
    ka: str
    en: str


class ClusterOut(BaseModel):
    index: int
    key: str
    name: Text
    description: Text
    size: int
    center: dict[str, float]


class KChoiceOut(BaseModel):
    k: int
    inertia: float = Field(description="For the elbow plot: lower = tighter clusters")
    silhouette: float = Field(description="-1 to 1; the best one chose k")


class DriverPointOut(BaseModel):
    """No user ids: only which point is the driver's own."""

    arrival_hour: float
    days_per_week: float
    cluster: int
    is_me: bool


class MineOut(BaseModel):
    status: Literal["ok", "anonymous", "not_enough_data"]
    cluster: int | None = None
    explanation: Explanation | None = None


class ClustersOut(BaseModel):
    k: int
    drivers: int
    choices: list[KChoiceOut]
    clusters: list[ClusterOut]
    points: list[DriverPointOut]
    mine: MineOut


@router.get("/clusters", response_model=ClustersOut, responses=error_responses(503))
def clusters(user: OptionalUser, session: Annotated[Session, Depends(get_session)]) -> ClustersOut:
    trained = ml_store.load()
    data = trained.metadata["clusters"]
    session.commit()
    user_id = user.id if user else None
    points = [
        DriverPointOut(
            arrival_hour=point["arrival_hour"],
            days_per_week=point["days_per_week"],
            cluster=label,
            is_me=point["user_id"] == user_id,
        )
        for point, label in trained.clusters["points"]
    ]
    return ClustersOut(
        k=data["k"],
        drivers=data["drivers"],
        choices=data["choices"],
        clusters=data["clusters"],
        points=points,
        mine=_mine(user, data["clusters"], trained.clusters["points"]),
    )


def _mine(user, clusters: list[dict], points) -> MineOut:
    if user is None:
        return MineOut(status="anonymous")
    own = next((p for p, _ in points if p["user_id"] == user.id), None)
    if user.driver_cluster is None or own is None or user.driver_cluster >= len(clusters):
        return MineOut(status="not_enough_data")
    cluster = clusters[user.driver_cluster]
    hour = own["arrival_hour"]
    at = f"{int(hour):02d}:{round((hour % 1) * 60) % 60:02d}"
    days = own["days_per_week"]
    return MineOut(
        status="ok",
        cluster=cluster["index"],
        explanation=Explanation(
            ka=f"თქვენ ხართ ჯგუფში „{cluster['name']['ka']}“ ({cluster['size']} მძღოლი): "
            f"მოდიხართ დაახლოებით {at}-ზე, კვირაში {days:.1f} დღე. K-means-მა თქვენი "
            f"ჩვევები ამ ჯგუფის ცენტრთან ყველაზე ახლოს იპოვა.",
            en=f"You are in “{cluster['name']['en']}” ({cluster['size']} drivers): you arrive "
            f"around {at}, {days:.1f} days a week. K-means found your habits closest to the "
            f"center of this cluster.",
        ),
    )
