"""The admin panel: the lot right now, operations on bookings and spots, users, rules, audit.

Every endpoint is for admins only.
"""

from collections import Counter, defaultdict
from datetime import datetime, time, timedelta
from decimal import Decimal
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.ai.knowledge import (
    KnowledgeChanges,
    knowledge_base,
    knowledge_changes,
    original_knowledge_base,
    points,
)
from app.core.clock import VirtualClock, get_clock
from app.core.config import Settings, get_settings
from app.core.db import get_session
from app.core.errors import AppError, ErrorKey, error_responses
from app.core.explanation import Explanation
from app.core.security import AdminUser
from app.datasources import DataSource, SpotStatus, get_data_source
from app.models import (
    LIVE_STATUSES,
    AuditAction,
    Booking,
    BookingStatus,
    CheckInMethod,
    Lot,
    Payment,
    PaymentStatus,
    Spot,
    SpotType,
    User,
    UserRole,
    Zone,
)
from app.services import audit, ml_store, runtime_config
from app.services.bookings import BookingService
from app.services.rules import rule_text

router = APIRouter(prefix="/admin", tags=["admin"], responses=error_responses(401, 403))

SessionDep = Annotated[Session, Depends(get_session)]
SourceDep = Annotated[DataSource, Depends(get_data_source)]
ClockDep = Annotated[VirtualClock, Depends(get_clock)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


def _midnight(now: datetime) -> datetime:
    return datetime.combine(now.date(), time(), now.tzinfo)


# --- dashboard ---


class StatusCounts(BaseModel):
    code: str
    name_ka: str
    name_en: str
    total: int = Field(description="Active spots")
    free: int
    booked: int
    occupied: int = Field(description="Includes leaving_soon")
    leaving_soon: int
    closed: int = Field(description="Spots that are not active")


class Revenue(BaseModel):
    """Simulated payments of today, up to now."""

    paid: str
    refunded: str
    net: str
    payments: int
    by_type: dict[str, str]


class VipUsage(BaseModel):
    spots: int
    in_use: int = Field(description="Booked or occupied now")
    bookings_today: int
    by_members: int = Field(description="VIP members and staff")
    prepaid: int = Field(description="Other drivers who paid in advance")
    revenue_today: str


class DashboardOut(BaseModel):
    now: datetime
    lots: list[StatusCounts]
    zones: list[StatusCounts]
    revenue: Revenue
    vip: VipUsage
    live_bookings: int


def _counts(code, name_ka, name_en, states, closed) -> StatusCounts:
    count = Counter(s.status for s in states)
    leaving = count[SpotStatus.LEAVING_SOON]
    return StatusCounts(
        code=code,
        name_ka=name_ka,
        name_en=name_en,
        total=len(states),
        free=count[SpotStatus.FREE],
        booked=count[SpotStatus.BOOKED],
        occupied=count[SpotStatus.OCCUPIED] + leaving,
        leaving_soon=leaving,
        closed=closed,
    )


@router.get("/dashboard", response_model=DashboardOut)
def dashboard(
    _: AdminUser, session: SessionDep, source: SourceDep, clock: ClockDep
) -> DashboardOut:
    now = clock.now()
    session.commit()  # the source reads with its own connection
    states = source.get_current_occupancy(now).spots
    zones = list(session.scalars(select(Zone).order_by(Zone.code)))
    lots = list(session.scalars(select(Lot).order_by(Lot.id)))
    closed = Counter(session.scalars(select(Spot.zone_id).where(Spot.is_active.is_(False))).all())
    by_zone = defaultdict(list)
    for state in states:
        by_zone[state.zone_code].append(state)
    zone_rows = [
        _counts(z.code, z.name_ka, z.name_en, by_zone[z.code], closed[z.id]) for z in zones
    ]
    lot_rows = []
    for lot in lots:
        own = [z for z in zones if z.lot_id == lot.id]
        lot_rows.append(
            _counts(
                lot.code,
                lot.name_ka,
                lot.name_en,
                [s for z in own for s in by_zone[z.code]],
                sum(closed[z.id] for z in own),
            )
        )

    midnight = _midnight(now)
    rows = session.execute(
        select(Payment.amount, Payment.status, Spot.type, Booking.user_id, Payment.is_prepayment)
        .join(Booking, Booking.id == Payment.booking_id)
        .join(Spot, Spot.id == Booking.spot_id)
        .where(Payment.created_at >= midnight, Payment.created_at <= now)
    ).all()
    paid = refunded = Decimal(0)
    by_type: dict[str, Decimal] = defaultdict(Decimal)
    for amount, status, spot_type, _user, _prepay in rows:
        sign = -1 if status == PaymentStatus.SIMULATED_REFUNDED else 1
        if sign > 0:
            paid += amount
        else:
            refunded += amount
        by_type[spot_type.value] += sign * amount

    vip_ids = set(session.scalars(select(Spot.id).where(Spot.type == SpotType.VIP, Spot.is_active)))
    in_use = sum(s.spot_id in vip_ids and s.status != SpotStatus.FREE for s in states)
    vip_bookings = session.execute(
        select(User.is_vip_member, User.role)
        .join(Booking, Booking.user_id == User.id)
        .where(
            Booking.spot_id.in_(vip_ids),
            Booking.created_at >= midnight,
            Booking.created_at <= now,
            Booking.check_in_deadline.is_not(None),
        )
    ).all()
    members = sum(vip or role == UserRole.STAFF for vip, role in vip_bookings)
    live = session.scalar(
        select(func.count())
        .select_from(Booking)
        .where(
            Booking.status.in_(LIVE_STATUSES),
            Booking.check_in_deadline.is_not(None),
            func.lower(Booking.period) <= now + timedelta(hours=24),
        )
    )
    return DashboardOut(
        now=now,
        lots=lot_rows,
        zones=zone_rows,
        revenue=Revenue(
            paid=f"{paid:.2f}",
            refunded=f"{refunded:.2f}",
            net=f"{paid - refunded:.2f}",
            payments=len(rows),
            by_type={k: f"{v:.2f}" for k, v in sorted(by_type.items())},
        ),
        vip=VipUsage(
            spots=len(vip_ids),
            in_use=in_use,
            bookings_today=len(vip_bookings),
            by_members=members,
            prepaid=len(vip_bookings) - members,
            revenue_today=f"{by_type.get(SpotType.VIP.value, Decimal(0)):.2f}",
        ),
        live_bookings=live or 0,
    )


# --- operations on bookings ---


class AdminBookingOut(BaseModel):
    id: int
    user_id: int
    user_name: str
    plate: str
    spot_id: int
    spot_code: str
    spot_type: SpotType
    zone_code: str
    start: datetime
    end: datetime
    status: BookingStatus
    check_in_deadline: datetime | None
    checked_in_at: datetime | None


def _booking_out(row) -> AdminBookingOut:
    booking, user, spot, zone_code = row
    return AdminBookingOut(
        id=booking.id,
        user_id=user.id,
        user_name=user.full_name,
        plate=user.plate_number,
        spot_id=spot.id,
        spot_code=spot.code,
        spot_type=spot.type,
        zone_code=zone_code,
        start=booking.period.lower,
        end=booking.period.upper,
        status=booking.status,
        check_in_deadline=booking.check_in_deadline,
        checked_in_at=booking.checked_in_at,
    )


def _booking_rows(session: Session):
    return (
        select(Booking, User, Spot, Zone.code)
        .join(User, User.id == Booking.user_id)
        .join(Spot, Spot.id == Booking.spot_id)
        .join(Zone, Zone.id == Spot.zone_id)
        # Only bookings made in the app: the history of the mock data is not for operations.
        .where(Booking.check_in_deadline.is_not(None))
    )


@router.get("/bookings", response_model=list[AdminBookingOut])
def bookings(
    _: AdminUser,
    session: SessionDep,
    clock: ClockDep,
    scope: Literal["live", "today"] = "live",
    q: Annotated[str | None, Query(max_length=50, description="Name, plate or spot")] = None,
) -> list[AdminBookingOut]:
    now = clock.now()
    query = _booking_rows(session)
    if scope == "live":
        query = query.where(Booking.status.in_(LIVE_STATUSES)).order_by(func.lower(Booking.period))
    else:
        midnight = _midnight(now)
        query = query.where(
            func.lower(Booking.period) < midnight + timedelta(days=1),
            func.upper(Booking.period) > midnight,
            Booking.created_at <= now,
        ).order_by(func.lower(Booking.period).desc())
    if q:
        like = f"%{q.strip()}%"
        query = query.where(
            or_(User.full_name.ilike(like), User.plate_number.ilike(like), Spot.code.ilike(like))
        )
    return [_booking_out(row) for row in session.execute(query.limit(200))]


def _own_booking(session: Session, booking_id: int) -> tuple[Booking, User]:
    booking = session.get(Booking, booking_id)
    if booking is None or booking.check_in_deadline is None:
        raise AppError(404, ErrorKey.BOOKING_NOT_FOUND)
    return booking, session.get_one(User, booking.user_id)


def _after(session: Session, booking_id: int) -> AdminBookingOut:
    row = session.execute(_booking_rows(session).where(Booking.id == booking_id)).one()
    return _booking_out(row)


OPERATIONS = {
    "check-in": AuditAction.CHECK_IN,
    "check-out": AuditAction.CHECK_OUT,
    "cancel": AuditAction.CANCEL,
}


@router.post(
    "/bookings/{booking_id}/{operation}",
    response_model=AdminBookingOut,
    responses=error_responses(404, 409),
)
def operate(
    booking_id: int,
    operation: Literal["check-in", "check-out", "cancel"],
    admin: AdminUser,
    session: SessionDep,
    source: SourceDep,
    clock: ClockDep,
    settings: SettingsDep,
) -> AdminBookingOut:
    """On behalf of the driver, with the same rules as when the driver does it."""
    booking, owner = _own_booking(session, booking_id)
    service = BookingService(session, source, clock, settings)
    if operation == "check-in":
        service.check_in(owner, booking_id, CheckInMethod.ADMIN)
    elif operation == "check-out":
        service.check_out(owner, booking_id)
    else:
        service.cancel(owner, booking_id)
    audit.record(session, OPERATIONS[operation], clock.now(), admin, booking=booking)
    session.commit()
    return _after(session, booking_id)


# --- spots and zones ---


class AdminSpotOut(BaseModel):
    id: int
    code: str
    type: SpotType
    is_active: bool
    status: SpotStatus | None = Field(description="Null for a closed spot")


class AdminZoneOut(BaseModel):
    id: int
    code: str
    lot_code: str
    name_ka: str
    name_en: str
    spots: list[AdminSpotOut]


@router.get("/spots", response_model=list[AdminZoneOut])
def spots(
    _: AdminUser, session: SessionDep, source: SourceDep, clock: ClockDep
) -> list[AdminZoneOut]:
    session.commit()
    status = {s.spot_id: s.status for s in source.get_current_occupancy(clock.now()).spots}
    lots = dict(session.execute(select(Lot.id, Lot.code)).all())
    by_zone = defaultdict(list)
    for spot in session.scalars(select(Spot).order_by(Spot.code)):
        by_zone[spot.zone_id].append(
            AdminSpotOut(
                id=spot.id,
                code=spot.code,
                type=spot.type,
                is_active=spot.is_active,
                status=status.get(spot.id) if spot.is_active else None,
            )
        )
    return [
        AdminZoneOut(
            id=z.id,
            code=z.code,
            lot_code=lots.get(z.lot_id, ""),
            name_ka=z.name_ka,
            name_en=z.name_en,
            spots=by_zone[z.id],
        )
        for z in session.scalars(select(Zone).order_by(Zone.code))
    ]


class SpotChange(BaseModel):
    is_active: bool | None = None
    type: SpotType | None = None


@router.patch("/spots/{spot_id}", response_model=AdminSpotOut, responses=error_responses(404))
def change_spot(
    spot_id: int, body: SpotChange, admin: AdminUser, session: SessionDep, clock: ClockDep
) -> AdminSpotOut:
    """Closing a spot keeps its bookings; it no longer shows up for new ones."""
    spot = session.get(Spot, spot_id, with_for_update=True)
    if spot is None:
        raise AppError(404, ErrorKey.SPOT_NOT_FOUND)
    before = {"is_active": spot.is_active, "type": spot.type.value}
    if body.is_active is not None:
        spot.is_active = body.is_active
    if body.type is not None:
        spot.type = body.type
    after = {"is_active": spot.is_active, "type": spot.type.value}
    if after != before:
        audit.record(
            session,
            AuditAction.SPOT,
            clock.now(),
            admin,
            spot_id=spot.id,
            before=before,
            after=after,
        )
    session.commit()
    return AdminSpotOut(
        id=spot.id, code=spot.code, type=spot.type, is_active=spot.is_active, status=None
    )


class ZoneChange(BaseModel):
    is_active: bool


@router.patch("/zones/{zone_id}", response_model=AdminZoneOut, responses=error_responses(404))
def change_zone(
    zone_id: int,
    body: ZoneChange,
    admin: AdminUser,
    session: SessionDep,
    source: SourceDep,
    clock: ClockDep,
) -> AdminZoneOut:
    """Open or close all spots of a section, e.g. for maintenance."""
    zone = session.get(Zone, zone_id)
    if zone is None:
        raise AppError(404, ErrorKey.ZONE_NOT_FOUND)
    changed = session.scalars(
        select(Spot)
        .where(Spot.zone_id == zone_id, Spot.is_active.is_not(body.is_active))
        .with_for_update()
    ).all()
    for spot in changed:
        spot.is_active = body.is_active
    if changed:
        audit.record(
            session,
            AuditAction.SPOT,
            clock.now(),
            admin,
            zone=zone.code,
            after={"is_active": body.is_active},
            spots=len(changed),
        )
    session.commit()
    return next(z for z in spots(admin, session, source, clock) if z.id == zone_id)


# --- users ---


class Text(BaseModel):
    ka: str
    en: str


class AdminUserOut(BaseModel):
    id: int
    full_name: str
    email: str
    role: UserRole
    plate: str
    trust_score: int
    is_vip_member: bool
    cluster: int | None
    cluster_name: Text | None
    no_shows: int = Field(description="In all of the history up to now")


def _cluster_names() -> list[dict]:
    try:
        return ml_store.load().metadata["clusters"]["clusters"]
    except (AppError, KeyError):
        return []


@router.get("/users", response_model=list[AdminUserOut])
def users(
    _: AdminUser,
    session: SessionDep,
    clock: ClockDep,
    q: Annotated[str | None, Query(max_length=50)] = None,
) -> list[AdminUserOut]:
    now = clock.now()
    no_shows = dict(
        session.execute(
            select(Booking.user_id, func.count())
            .where(Booking.status == BookingStatus.NO_SHOW, Booking.check_in_deadline <= now)
            .group_by(Booking.user_id)
        ).all()
    )
    query = select(User).order_by(User.trust_score, User.full_name)
    if q:
        like = f"%{q.strip()}%"
        query = query.where(
            or_(User.full_name.ilike(like), User.email.ilike(like), User.plate_number.ilike(like))
        )
    clusters = _cluster_names()
    return [
        AdminUserOut(
            id=u.id,
            full_name=u.full_name,
            email=u.email,
            role=u.role,
            plate=u.plate_number,
            trust_score=u.trust_score,
            is_vip_member=u.is_vip_member,
            cluster=u.driver_cluster,
            cluster_name=Text(**clusters[u.driver_cluster]["name"])
            if u.driver_cluster is not None and u.driver_cluster < len(clusters)
            else None,
            no_shows=no_shows.get(u.id, 0),
        )
        for u in session.scalars(query)
    ]


class TrustChange(BaseModel):
    score: int = Field(ge=0, le=150)
    reason: str = Field(min_length=3, max_length=200)


@router.post("/users/{user_id}/trust", response_model=AdminUserOut, responses=error_responses(404))
def change_trust(
    user_id: int, body: TrustChange, admin: AdminUser, session: SessionDep, clock: ClockDep
) -> AdminUserOut:
    user = session.get(User, user_id, with_for_update=True)
    if user is None:
        raise AppError(404, ErrorKey.USER_NOT_FOUND)
    before = user.trust_score
    user.trust_score = body.score
    audit.record(
        session,
        AuditAction.TRUST,
        clock.now(),
        admin,
        user_id=user.id,
        before=before,
        after=body.score,
        reason=body.reason.strip(),
    )
    session.commit()
    return next(u for u in users(admin, session, clock) if u.id == user_id)


# --- rule settings ---


class SettingOut(BaseModel):
    name: str
    kind: runtime_config.Kind
    value: Any
    default: Any
    low: float
    high: float


def _settings_out(settings: Settings) -> list[SettingOut]:
    defaults = runtime_config.defaults(settings)
    values = runtime_config.current(settings)

    def show(value: Any) -> Any:
        return f"{value:.2f}" if isinstance(value, Decimal) else value

    return [
        SettingOut(
            name=e.name,
            kind=e.kind,
            value=show(values[e.name]),
            default=show(defaults[e.name]),
            low=e.low,
            high=e.high,
        )
        for e in runtime_config.EDITABLE
    ]


@router.get("/settings", response_model=list[SettingOut])
def rule_settings(_: AdminUser, settings: SettingsDep) -> list[SettingOut]:
    return _settings_out(settings)


class SettingsChange(BaseModel):
    #: Money as strings like "3.00"; numbers otherwise.
    values: dict[str, Decimal] = Field(min_length=1)


@router.put("/settings", response_model=list[SettingOut], responses=error_responses(422))
def change_settings(
    body: SettingsChange,
    admin: AdminUser,
    session: SessionDep,
    settings: SettingsDep,
    clock: ClockDep,
) -> list[SettingOut]:
    """Applies at once, to every request; kept over a restart."""
    now = clock.now()
    before = runtime_config.current(settings)
    runtime_config.change_settings(session, settings, body.values, now, admin.id)
    after = runtime_config.current(settings)
    changed = {k: str(after[k]) for k in after if after[k] != before[k]}
    if changed:
        audit.record(session, AuditAction.SETTINGS, now, admin, changed=changed)
    session.commit()
    return _settings_out(settings)


@router.delete("/settings", response_model=list[SettingOut])
def reset_settings(
    admin: AdminUser, session: SessionDep, settings: SettingsDep, clock: ClockDep
) -> list[SettingOut]:
    now = clock.now()
    runtime_config.reset_settings(session, settings, now, admin.id)
    audit.record(session, AuditAction.SETTINGS, now, admin, reset=True)
    session.commit()
    return _settings_out(settings)


# --- the knowledge base ---


class AdminRuleOut(BaseModel):
    id: str
    topic: str
    formula: str
    text: Explanation
    enabled: bool
    #: Trust rules: the size of the penalty or reward, and what the file says.
    points: int | None
    default_points: int | None


class ParameterOut(BaseModel):
    name: str
    value: int
    default: int
    unit: str | None
    low: int
    high: int


class KnowledgeOut(BaseModel):
    rules: list[AdminRuleOut]
    parameters: list[ParameterOut]


def _knowledge_out(settings: Settings) -> KnowledgeOut:
    kb, original = knowledge_base(), original_knowledge_base()
    disabled = knowledge_changes().disabled
    rules = []
    for rule_id, rule in original.rules.items():
        shown = kb.rules.get(rule_id, rule)
        is_trust = rule.topic == "trust"
        rules.append(
            AdminRuleOut(
                id=rule_id,
                topic=rule.topic,
                formula=shown.formula,
                text=rule_text(shown, settings),
                enabled=rule_id not in disabled,
                points=abs(points(shown.conclusion.atom)) if is_trust else None,
                default_points=abs(points(rule.conclusion.atom)) if is_trust else None,
            )
        )
    parameters = [
        ParameterOut(
            name=name,
            value=kb.parameters[name].value,
            default=p.value,
            unit=p.unit,
            low=runtime_config.PARAMETER_BOUNDS[name][0],
            high=runtime_config.PARAMETER_BOUNDS[name][1],
        )
        for name, p in original.parameters.items()
        if name in runtime_config.PARAMETER_BOUNDS
    ]
    return KnowledgeOut(rules=rules, parameters=parameters)


@router.get("/knowledge", response_model=KnowledgeOut)
def knowledge(_: AdminUser, settings: SettingsDep) -> KnowledgeOut:
    return _knowledge_out(settings)


class KnowledgeChange(BaseModel):
    parameters: dict[str, int] = Field(default_factory=dict)
    points: dict[str, int] = Field(default_factory=dict)
    disabled: list[str] = Field(default_factory=list)


@router.put("/knowledge", response_model=KnowledgeOut, responses=error_responses(422))
def change_knowledge(
    body: KnowledgeChange,
    admin: AdminUser,
    session: SessionDep,
    settings: SettingsDep,
    clock: ClockDep,
) -> KnowledgeOut:
    """Replaces all changes: what is not sent is as the rules file says."""
    now = clock.now()
    runtime_config.change_knowledge(
        session,
        KnowledgeChanges(
            parameters=body.parameters, points=body.points, disabled=frozenset(body.disabled)
        ),
        now,
        admin.id,
    )
    audit.record(session, AuditAction.KNOWLEDGE, now, admin, **body.model_dump())
    session.commit()
    return _knowledge_out(settings)


# --- audit ---


class AuditLineOut(BaseModel):
    at: datetime
    kind: str
    booking_id: int | None
    user: str | None
    spot: str | None
    actor: str | None
    details: dict[str, Any]


@router.get("/audit", response_model=list[AuditLineOut])
def audit_log(
    _: AdminUser,
    session: SessionDep,
    clock: ClockDep,
    booking_id: int | None = None,
    user_id: int | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> list[AuditLineOut]:
    lines = audit.audit_log(
        session, clock.now(), booking_id=booking_id, user_id=user_id, limit=limit
    )
    return [AuditLineOut(**line.__dict__) for line in lines]
