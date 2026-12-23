"""Turns a typed request into a booking to confirm or a price: the parser of ``app.ai.nlp``,
the sections of the campus, the tariffs and the free spots.

Nothing is booked here: the driver confirms, and the usual booking endpoint books.

AI area: NLP
"""

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.nlp import Intent, ParsedBooking, parse_booking
from app.ai.nlp.booking_parser import REQUIRED
from app.ai.nlp.llm import ask_llm
from app.core.clock import VirtualClock
from app.core.config import Settings
from app.core.errors import AppError, ErrorKey
from app.core.explanation import Explanation
from app.datasources import DataSource
from app.models import Lot, Spot, SpotType, User, Zone
from app.services.alternatives import open_spots
from app.services.bookings import BookingService
from app.services.pricing import Cost
from app.services.rules import bookable_types

LOT_CODES = {"west": "W", "central": "C", "north_east": "NE"}

_KA_WEEKDAYS = ["ორშ", "სამ", "ოთხ", "ხუთ", "პარ", "შაბ", "კვი"]
_KA_MONTHS = ["იან", "თებ", "მარ", "აპრ", "მაი", "ივნ", "ივლ", "აგვ", "სექ", "ოქტ", "ნოე", "დეკ"]
_TYPE_WORDS = {
    SpotType.REGULAR: ("ჩვეულებრივ ადგილზე", "a regular spot"),
    SpotType.VIP: ("VIP ადგილზე", "a VIP spot"),
    SpotType.DISABLED: ("შშმ პირის ადგილზე", "an accessible spot"),
    SpotType.STAFF: ("თანამშრომლის ადგილზე", "a staff spot"),
    SpotType.EV: ("ელექტრომობილის ადგილზე", "an EV charging spot"),
}


@dataclass(frozen=True)
class Suggestion:
    spot: Spot
    zone_code: str
    #: A VIP spot for somebody who is not a member: pay the estimate in advance (simulated).
    prepay: bool


@dataclass
class Interpretation:
    parsed: ParsedBooking
    source: str = "rules"
    start: datetime | None = None
    end: datetime | None = None
    #: Section codes the request allows; empty = any.
    zones: list[str] = field(default_factory=list)
    unknown_zone: str | None = None
    cost: Cost | None = None
    suggestion: Suggestion | None = None
    #: Why this request cannot be booked as it is.
    problem: ErrorKey | None = None
    problem_params: dict = field(default_factory=dict)
    explanation: Explanation | None = None


def interpret(
    session: Session,
    source: DataSource,
    clock: VirtualClock,
    settings: Settings,
    user: User | None,
    text: str,
) -> Interpretation:
    now = clock.now()
    result = Interpretation(parsed=parse_booking(text, now))
    parsed = result.parsed
    if settings.nlp_llm_fallback and parsed.confidence < settings.nlp_llm_threshold:
        _ask_llm(result, settings, now)

    result.zones, result.unknown_zone = resolve_zone(session, parsed.zone, parsed.lot)
    if parsed.date and parsed.start_time and parsed.duration_minutes:
        start = datetime.combine(parsed.date, parsed.start_time, tzinfo=clock.tz)
        if parsed.starts_now:
            start = now.replace(second=0, microsecond=0)
        result.start, result.end = start, start + timedelta(minutes=parsed.duration_minutes)
        _check_and_price(result, session, source, clock, settings, user, now)
    result.explanation = explain(result, now.date())
    return result


def _ask_llm(result: Interpretation, settings: Settings, now: datetime) -> None:
    parsed = result.parsed
    answer = ask_llm(parsed.text, now.date(), settings.nlp_llm_model)
    if answer is None:
        return
    filled = False
    for name, value in (
        ("date", answer.date),
        ("start_time", answer.start_time),
        ("duration_minutes", answer.duration_minutes),
        ("zone", answer.zone and answer.zone.upper()),
        ("spot_type", answer.spot_type),
    ):
        if getattr(parsed, name) is None and value is not None:
            setattr(parsed, name, value)
            filled = True
    if answer.intent == "price":
        parsed.intent = Intent.PRICE
    if filled:
        values = {
            "date": parsed.date,
            "start_time": parsed.start_time,
            "duration": parsed.duration_minutes,
        }
        parsed.missing = [n for n in REQUIRED[parsed.intent] if values[n] is None]
        parsed.confidence = max(parsed.confidence, 0.75)
        result.source = "llm"


def resolve_zone(
    session: Session, token: str | None, lot: str | None
) -> tuple[list[str], str | None]:
    """The sections meant by "W1", "zone C" (the Central lot) or "the west lot"; a token that
    names nothing comes back as unknown."""
    zones = session.execute(select(Zone.code, Lot.code).join(Lot, Zone.lot_id == Lot.id)).all()
    if token:
        exact = [code for code, _ in zones if code == token]
        by_lot = [code for code, lot_code in zones if lot_code == token]
        by_letter = [code for code, _ in zones if code.startswith(token)]
        found = exact or by_lot or by_letter
        if found:
            return sorted(found), None
        if lot is None:
            return [], token
    if lot:
        return sorted(code for code, lot_code in zones if lot_code == LOT_CODES[lot]), (
            token if token else None
        )
    return [], None


def _check_and_price(
    result: Interpretation,
    session: Session,
    source: DataSource,
    clock: VirtualClock,
    settings: Settings,
    user: User | None,
    now: datetime,
) -> None:
    parsed, start, end = result.parsed, result.start, result.end
    assert start and end
    spot_type = SpotType(parsed.spot_type) if parsed.spot_type else SpotType.REGULAR
    try:
        result.cost = BookingService(session, source, clock, settings).quote(spot_type, start, end)
    except AppError as error:
        result.problem, result.problem_params = ErrorKey(error.key), error.params
        return
    if parsed.intent is Intent.PRICE:
        return
    if start < now - timedelta(minutes=settings.booking_start_tolerance_minutes):
        result.problem = ErrorKey.START_IN_PAST
        return

    allowed = bookable_types(user, prepaid=True)
    if parsed.spot_type:
        if spot_type not in allowed:
            result.problem = ErrorKey.SPOT_TYPE_NOT_ALLOWED
            return
        types = {spot_type}
    else:
        types = set(bookable_types(user))
    zone_ids = dict(session.execute(select(Zone.id, Zone.code)).all())
    spots = [
        s
        for s in open_spots(session, source, types, start, end)
        if not result.zones or zone_ids[s.zone_id] in result.zones
    ]
    if not spots:
        result.problem = ErrorKey.NO_FREE_SPOT
        return
    # Nobody who did not ask for one gets a charger or a special spot while regular ones are free.
    best = min(spots, key=lambda s: (s.type != spot_type, s.walk_m, s.id))
    result.suggestion = Suggestion(
        spot=best,
        zone_code=zone_ids[best.zone_id],
        prepay=best.type not in bookable_types(user),
    )


# --- explanation ---


def _day(day: date, today: date) -> tuple[str, str]:
    ka = f"{_KA_WEEKDAYS[day.weekday()]}, {day.day} {_KA_MONTHS[day.month - 1]}"
    en = f"{day:%a} {day.day} {day:%b}"
    relative = {0: ("დღეს", "today"), 1: ("ხვალ", "tomorrow"), 2: ("ზეგ", "the day after tomorrow")}
    if words := relative.get((day - today).days):
        return f"{words[0]}, {ka}", f"{words[1]}, {en}"
    return ka, en


def _duration(minutes: int) -> tuple[str, str]:
    hours, rest = divmod(minutes, 60)
    ka = " ".join(p for p in (f"{hours} სთ" if hours else "", f"{rest} წთ" if rest else "") if p)
    en = " ".join(p for p in (f"{hours} h" if hours else "", f"{rest} min" if rest else "") if p)
    return ka, en


def _clock(moment: time | datetime) -> str:
    return f"{moment:%H:%M}"


def explain(result: Interpretation, today: date) -> Explanation:
    parsed = result.parsed
    ka: list[str] = []
    en: list[str] = []
    if parsed.date and parsed.start_time:
        day_ka, day_en = _day(parsed.date, today)
        if result.start and result.end:
            period = f"{_clock(result.start)}–{_clock(result.end)}"
            dur_ka, dur_en = _duration(parsed.duration_minutes or 0)
            ka.append(f"{day_ka}, {period} ({dur_ka})")
            en.append(f"{day_en}, {period} ({dur_en})")
        else:
            ka.append(f"{day_ka}, {_clock(parsed.start_time)}-დან")
            en.append(f"{day_en}, from {_clock(parsed.start_time)}")
    elif parsed.date:
        day_ka, day_en = _day(parsed.date, today)
        ka.append(day_ka)
        en.append(day_en)
    if result.zones:
        ka.append(f"სექცია {', '.join(result.zones)}")
        en.append(f"section {', '.join(result.zones)}")
    if parsed.spot_type:
        type_ka, type_en = _TYPE_WORDS[SpotType(parsed.spot_type)]
        ka.append(type_ka)
        en.append(type_en)
    head_ka = "გავიგე: " + "; ".join(ka) + "." if ka else "ჯავშნის დეტალები ვერ ამოვიცანი."
    head_en = "Understood: " + "; ".join(en) + "." if en else "I could not find booking details."
    lines_ka, lines_en = [head_ka], [head_en]

    def add(text_ka: str, text_en: str) -> None:
        lines_ka.append(text_ka)
        lines_en.append(text_en)

    if result.unknown_zone:
        add(
            f"სექცია {result.unknown_zone} არ არსებობს, ამიტომ ნებისმიერი სექცია გამოდგება.",
            f"There is no section {result.unknown_zone}, so any section will do.",
        )
    if "pm" in parsed.assumed and parsed.start_time:
        add(
            f"{parsed.start_time.hour - 12} ჩავთვალე როგორც {_clock(parsed.start_time)}.",
            f"I took {parsed.start_time.hour - 12} as {_clock(parsed.start_time)}.",
        )
    if "date" in parsed.assumed:
        add("დღე არ იყო მითითებული: ავიღე უახლოესი.", "No day given: I took the next one.")
    if result.source == "llm":
        add(
            "წესები ვერ დარწმუნდა: დაეხმარა ენის მოდელი.",
            "The rules were unsure: a language model helped.",
        )
    if result.cost is not None and result.start and result.end:
        total = f"{result.cost.total.quantize(Decimal('0.01'))} ₾"
        total_ka = total.replace(".", ",")  # as formatMoney() writes it
        spot_type = SpotType(parsed.spot_type) if parsed.spot_type else SpotType.REGULAR
        type_ka, type_en = _TYPE_WORDS[spot_type]
        dur_ka, dur_en = _duration(parsed.duration_minutes or 0)
        add(
            f"{dur_ka} {type_ka} {_clock(result.start)}-დან ღირს {total_ka}, თუ დროზე წახვალთ.",
            f"{dur_en} on {type_en} from {_clock(result.start)} costs {total}"
            " if you leave on time.",
        )
    if result.suggestion:
        spot = result.suggestion.spot
        add(
            f"{spot.code} მაშინ თავისუფალია და მთავარ შენობასთან ყველაზე ახლოსაა "
            f"({round(spot.walk_m)} მ ფეხით).",
            f"{spot.code} is free then and the closest to the main building "
            f"({round(spot.walk_m)} m on foot).",
        )
    return Explanation(ka=" ".join(lines_ka), en=" ".join(lines_en))
