"""Hourly forecasts of the zones: regression (Machine Learning) or the LSTM (Neural Networks).
Only for admins.

The LSTM itself lives in ``app.services.neural_forecast``; every answer names the area of the
model that made it.

AI area: Machine Learning
"""

from datetime import datetime, timedelta
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.ai.neural.lstm import HORIZON, LOOKBACK
from app.core.clock import VirtualClock, get_clock
from app.core.db import get_session
from app.core.errors import AppError, ErrorKey, error_responses
from app.core.explanation import Explanation
from app.core.security import AdminUser
from app.services import ml_store
from app.services.forecast import predict_hours
from app.services.ml_data import HourlyData, load_hourly
from app.services.neural_forecast import forecast_windows

router = APIRouter(prefix="/forecast", tags=["forecast"])

HOUR = timedelta(hours=1)
#: Past hours shown with their actual values next to the forecast.
PAST_HOURS = 12
MODEL_NAMES = {
    "linear": ("ლინეარული რეგრესია", "Linear regression"),
    "boosting": ("გრადიენტული ბუსტინგი", "Gradient boosting"),
    "lstm": ("LSTM", "LSTM"),
}

ModelName = Literal["linear", "boosting", "lstm"]
Target = Literal["occupancy", "revenue"]


class PointOut(BaseModel):
    at: datetime
    #: Occupancy as a share (0 to 1); revenue in GEL, as a string like every amount.
    actual: float | Decimal | None = Field(description="Only for hours that are over")
    predicted: float | Decimal | None


class ZoneForecastOut(BaseModel):
    code: str
    name_ka: str
    name_en: str
    capacity: int
    points: list[PointOut]


class ForecastOut(BaseModel):
    model: ModelName
    area: Literal["machine_learning", "neural_networks"]
    target: Target
    #: The first hour ahead: the current one.
    origin: datetime
    trained_until: datetime
    test_mae: float = Field(description="On the held-out weeks, in the unit of the target")
    zones: list[ZoneForecastOut]
    explanation: Explanation


def _value(target: str, value: float | None) -> float | Decimal | None:
    if value is None:
        return None
    if target == "revenue":
        return Decimal(str(round(value, 2))).quantize(Decimal("0.01"))
    return round(value, 4)


@router.get("/zones", response_model=ForecastOut, responses=error_responses(401, 403, 422, 503))
def zones(
    _: AdminUser,
    session: Annotated[Session, Depends(get_session)],
    clock: Annotated[VirtualClock, Depends(get_clock)],
    hours: Annotated[int, Query(ge=1, le=24, description="The LSTM looks 6 hours ahead")] = 6,
    model: ModelName = "boosting",
    target: Target = "occupancy",
) -> ForecastOut:
    """The next hours of every zone, and the last 12 with what really happened."""
    if model == "lstm" and hours > HORIZON:
        raise AppError(422, ErrorKey.VALIDATION, fields="hours")
    if model == "lstm" and target != "occupancy":
        raise AppError(422, ErrorKey.VALIDATION, fields="target")
    trained = ml_store.load()
    now = clock.now()
    origin = now.replace(minute=0, second=0, microsecond=0)
    first = origin - HOUR * (PAST_HOURS if model != "lstm" else LOOKBACK + HORIZON)
    data = load_hourly(session, first, origin + HOUR * hours, known_until=now)
    session.commit()
    shown = [h for h in data.hours if h >= origin - HOUR * PAST_HOURS]
    predicted = _predict(trained, model, target, data, origin)
    actual = data.occupancy if target == "occupancy" else data.revenue
    zones_out = [
        ZoneForecastOut(
            code=zone.code,
            name_ka=zone.name_ka,
            name_en=zone.name_en,
            capacity=zone.capacity,
            points=[
                PointOut(
                    at=hour,
                    actual=_value(target, actual.get((zone.code, hour), 0.0))
                    if hour < origin
                    else None,
                    predicted=_value(target, predicted.get((zone.code, hour))),
                )
                for hour in shown
            ],
        )
        for zone in data.zones
    ]
    metadata = trained.metadata
    if model == "lstm":
        test_mae = metadata["lstm"]["comparison"]["models"]["lstm"]["mae"]
    else:
        test_mae = metadata["regression"][target][model]["mae"]
    return ForecastOut(
        model=model,
        area="neural_networks" if model == "lstm" else "machine_learning",
        target=target,
        origin=origin,
        trained_until=datetime.fromisoformat(metadata["trained_until"]),
        test_mae=test_mae,
        zones=zones_out,
        explanation=_explain(model, target, data, predicted, origin, test_mae),
    )


def _predict(trained, model: str, target: str, data: HourlyData, origin: datetime) -> dict:
    """(zone, hour) -> prediction. The LSTM forecasts from now and, to compare with what
    happened, from 6 hours ago."""
    if model != "lstm":
        return predict_hours(trained.regression[target][model], data, data.hours)
    now_index = data.hours.index(origin)
    found, values = forecast_windows(trained.lstm, data, [now_index - HORIZON, now_index])
    predicted = {}
    for (zone, start), row in zip(found.origins, values, strict=True):
        for step, value in enumerate(row):
            if start + step < len(data.hours):
                predicted[zone, data.hours[start + step]] = float(value)
    return predicted


def _explain(model, target, data, predicted, origin, test_mae) -> Explanation:
    ahead = {key: v for key, v in predicted.items() if key[1] >= origin}
    (zone, hour), top = max(ahead.items(), key=lambda item: item[1])
    ka_model, en_model = MODEL_NAMES[model]
    at = f"{hour:%H:%M}"
    if target == "occupancy":
        ka_what = f"ყველაზე დატვირთული იქნება სექცია {zone}: {top:.0%} {at}-ზე"
        en_what = f"section {zone} will be the fullest: {top:.0%} at {at}"
        ka_error = f"{test_mae * 100:.1f} პროცენტული პუნქტით"
        en_error = f"{test_mae * 100:.1f} percentage points"
    else:
        ka_what = f"ყველაზე მეტ შემოსავალს მოიტანს სექცია {zone}: {top:.2f} ₾ {at}-ზე"
        en_what = f"section {zone} will bring the most revenue: {top:.2f} GEL at {at}"
        ka_error = f"{test_mae:.2f} ₾-ით"
        en_error = f"{test_mae:.2f} GEL"
    return Explanation(
        ka=f"{ka_model}: {ka_what}. გამოცდის კვირებში ის საშუალოდ {ka_error} ცდებოდა.",
        en=f"{en_model}: {en_what}. On the held-out weeks it was off by {en_error} on average.",
    )
