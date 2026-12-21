"""Trains the models of ``app.ai.probability`` on the past and answers questions with them.

AI area: Uncertainty
"""

import logging
from collections.abc import Collection
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from functools import lru_cache
from threading import Lock

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.ai.probability.chance import Chance, SpotModels, chance_free, train
from app.ai.probability.history import SpotHistory, days_between
from app.ai.probability.spot_hmm import FREE, STATES, day_steps, observe, true_state
from app.core.clock import TBILISI, get_clock
from app.core.db import SessionLocal
from app.core.explanation import Explanation
from app.models import SpotType, Zone
from app.services.history import load_history, load_timetable

logger = logging.getLogger(__name__)

TRAINING_DAYS = 90
#: The habits of drivers change slowly, so the models are renewed only once a week.
MAX_AGE = timedelta(days=7)
#: Further ahead, the models for the next 15 and 30 minutes say too little.
MAX_AHEAD = timedelta(hours=3)


def midnight(day: date) -> datetime:
    return datetime.combine(day, time(), TBILISI)


def train_until(session: Session, until: date) -> SpotModels:
    """Learn from the days before ``until``."""
    start = until - timedelta(days=TRAINING_DAYS)
    histories = load_history(session, midnight(start), midnight(until))
    timetable = load_timetable(session)
    zones = session.scalars(select(Zone.code).order_by(Zone.code)).all()
    session.commit()  # training takes seconds and needs no database
    return train(histories, timetable, zones, days_between(start, until), TBILISI)


class Predictor:
    """The models of this process, trained when they are needed first.

    They never know the future: after a jump of the demo clock to the past they are trained
    again.
    """

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory
        self._lock = Lock()
        self._trained: tuple[date, SpotModels] | None = None

    def models(self, now: datetime) -> tuple[date, SpotModels]:
        """The first day that the models have not seen, and the models."""
        today = now.astimezone(TBILISI).date()
        with self._lock:
            if self._trained is None or not timedelta() <= today - self._trained[0] <= MAX_AGE:
                with self._session_factory() as session:
                    self._trained = today, train_until(session, today)
            return self._trained

    def warm_up(self) -> None:
        """Train in the background, so that the first visitor does not have to wait."""
        try:
            self.models(get_clock().now())
        except Exception:
            logger.exception("Training the predictions failed; the next request tries again")


@lru_cache
def get_predictor() -> Predictor:
    """FastAPI dependency."""
    return Predictor(SessionLocal)


def spot_histories(session: Session, day: date, spot_ids: Collection[int]) -> list[SpotHistory]:
    """The day itself and the one before it, for cars that stayed overnight."""
    start = midnight(day - timedelta(days=1))
    return load_history(session, start, start + timedelta(days=2), spot_ids)


# --- the chance of a spot ---


@dataclass(frozen=True)
class SpotChance:
    at: datetime
    probability: float
    explanation: Explanation


def spot_chance(
    models: SpotModels,
    history: SpotHistory,
    now: datetime,
    at: datetime,
    *,
    grace: timedelta,
    user_id: int | None,
    spot_type: SpotType,
    allowed_types: Collection[SpotType],
) -> SpotChance:
    if spot_type not in allowed_types:
        reason = Explanation(
            ka="ამ ტიპის ადგილს თქვენ ვერ გამოიყენებთ.",
            en="You may not use this type of spot.",
        )
        return SpotChance(at, 0.0, reason)
    found = chance_free(models, history, now, at, grace=grace, user_id=user_id)
    return SpotChance(at, found.probability, _explain(found, history.as_of(now), now, at))


def _explain(chance: Chance, history: SpotHistory, now: datetime, at: datetime) -> Explanation:
    ka, en = [], []

    def percent(share: float) -> int:
        return min(max(round(share * 100), 1), 99)

    visit = history.visit_at(now)
    if visit is not None and chance.car_gone is not None:
        p = percent(chance.car_gone)
        if visit.leaving_at is not None:
            when = visit.leaving_at.astimezone(TBILISI)
            ka.append(f"მძღოლმა თქვა, რომ დაახლოებით {when:%H:%M}-ზე გავა")
            en.append(f"The driver said they would leave at about {when:%H:%M}")
        elif visit.booking_end is not None:
            when = visit.booking_end.astimezone(TBILISI)
            ka.append(f"აქ მდგომი მანქანის ჯავშანი {when:%H:%M}-ზე მთავრდება")
            en.append(f"The booking of the parked car ends at {when:%H:%M}")
        else:
            ka.append("აქ მანქანა დგას ჯავშნის გარეშე")
            en.append("A car without a booking is parked here")
        ka[-1] += f"; {at:%H:%M}-მდე გასვლის ალბათობა {p}%-ია."
        en[-1] += f"; the chance that the car is gone by {at:%H:%M} is {p}%."
    if chance.booking_gone is not None:
        p = percent(chance.booking_gone)
        ka.append(f"ადგილი სხვას აქვს დაჯავშნილი; ალბათობა, რომ არ დასჭირდება, {p}%-ია.")
        en.append(
            f"Somebody else has booked the spot; the chance that they do not need it is {p}%."
        )
    if chance.not_taken is not None:
        p = percent(1 - chance.not_taken)
        ka.append(f"ადგილი ახლა თავისუფალია; მსგავს დროს მისი დაკავების ალბათობა {p}%-ია.")
        en.append(f"The spot is free now; at times like this it is taken with a chance of {p}%.")
    if not ka:
        ka.append("ადგილი თქვენთვისაა დაჯავშნილი.")
        en.append("The spot is booked for you.")
    return Explanation(ka=" ".join(ka), en=" ".join(en))


# --- the HMM of a day ---


@dataclass(frozen=True)
class HmmStep:
    at: datetime
    observation: str
    belief: list[float]
    viterbi: str
    actual: str


@dataclass(frozen=True)
class HmmDay:
    steps: list[HmmStep]
    #: Share of steps where Viterbi was right; None without steps.
    accuracy: float | None
    explanation: Explanation


def hmm_day(models: SpotModels, history: SpotHistory, day: date, now: datetime) -> HmmDay:
    today = history.as_of(now).on(day)
    moments = day_steps(day, TBILISI, now)
    observations = [observe(today, moment) for moment in moments]
    beliefs = models.hmm.forward(observations)
    path = models.hmm.viterbi(observations)
    steps = [
        HmmStep(moment, symbol, belief, state, true_state(today, moment))
        for moment, symbol, belief, state in zip(moments, observations, beliefs, path, strict=True)
    ]
    if not steps:
        nothing = Explanation(
            ka="ამ დღის დაკვირვებები ჯერ არ არის: ისინი 08:00-დან იწყება.",
            en="There are no observations of this day yet: they start at 08:00.",
        )
        return HmmDay([], None, nothing)
    accuracy = sum(s.viterbi == s.actual for s in steps) / len(steps)
    last = steps[-1]
    free = round(last.belief[STATES.index(FREE)] * 100)
    return HmmDay(
        steps,
        accuracy,
        Explanation(
            ka=f"Forward ალგორითმით, {last.at:%H:%M}-ზე ადგილი {free}% ალბათობით თავისუფალია. "
            f"Viterbi-ს ყველაზე სავარაუდო მიმდევრობა რეალობას ნაბიჯების "
            f"{accuracy:.0%}-ში დაემთხვა.",
            en=f"By the forward algorithm, the spot is free at {last.at:%H:%M} with a probability "
            f"of {free}%. The most likely sequence, found by Viterbi, was right in "
            f"{accuracy:.0%} of the steps.",
        ),
    )
