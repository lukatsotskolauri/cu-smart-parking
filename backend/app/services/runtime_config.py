"""Rule settings and knowledge-base changes that an admin makes while the app runs.

They are kept in ``app_settings`` and applied again when the server starts. The settings
change the one ``Settings`` object of the app in place, so every request sees them at once.
"""

import logging
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.ai.knowledge import (
    KnowledgeChanges,
    change_knowledge_base,
    knowledge_changes,
    original_knowledge_base,
    points,
)
from app.core.config import Settings
from app.core.errors import AppError, ErrorKey
from app.models import AppSetting

logger = logging.getLogger(__name__)

SETTINGS_KEY = "rules"
KNOWLEDGE_KEY = "knowledge"

Kind = Literal["minutes", "hours", "count", "money", "share"]


@dataclass(frozen=True)
class Editable:
    name: str
    kind: Kind
    low: float
    high: float


#: The rules of the app that an admin may change; the knowledge base has its own.
EDITABLE = (
    Editable("no_show_grace_minutes", "minutes", 1, 120),
    Editable("check_in_reminder_minutes", "minutes", 1, 119),
    Editable("check_in_early_minutes", "minutes", 0, 120),
    Editable("auto_check_out_minutes", "minutes", 0, 240),
    Editable("booking_max_hours", "hours", 1, 24),
    Editable("booking_max_per_day", "count", 1, 20),
    Editable("no_show_fee", "money", 0, 100),
    Editable("overtime_surcharge_per_hour", "money", 0, 100),
    Editable("punctuality_tolerance_minutes", "minutes", 0, 60),
    Editable("zone_load_limit", "share", 0.5, 1),
)
BY_NAME = {e.name: e for e in EDITABLE}

#: Knowledge-base parameters an admin may change, with their bounds.
PARAMETER_BOUNDS = {
    "max_active": (1, 5),
    "low_trust": (0, 150),
    "low_trust_hours": (0, 24),
    "free_cancel_minutes": (0, 240),
}
MAX_POINTS = 50

_defaults: dict[str, Any] = {}


def defaults(settings: Settings) -> dict[str, Any]:
    """The values before any admin changed them: from the environment or the code."""
    if not _defaults:
        _defaults.update({e.name: getattr(settings, e.name) for e in EDITABLE})
    return dict(_defaults)


def current(settings: Settings) -> dict[str, Any]:
    return {e.name: getattr(settings, e.name) for e in EDITABLE}


def _store(session: Session, key: str, value: Any, at: datetime, by: int | None) -> None:
    row = session.get(AppSetting, key)
    if row is None:
        session.add(AppSetting(key=key, value=value, updated_at=at, updated_by=by))
    else:
        row.value, row.updated_at, row.updated_by = value, at, by


def _checked(settings: Settings, changes: dict[str, Any]) -> dict[str, Any]:
    values = current(settings)
    for name, value in changes.items():
        editable = BY_NAME.get(name)
        if editable is None:
            raise AppError(422, ErrorKey.VALIDATION, fields=name)
        number = Decimal(str(value))
        if not editable.low <= number <= editable.high:
            raise AppError(422, ErrorKey.VALIDATION, fields=name)
        values[name] = value
    try:
        # Runs the checks of the settings, e.g. the reminder comes before the grace ends.
        checked = type(settings).model_validate({**settings.model_dump(), **values})
    except ValidationError as error:
        names = ",".join(str(e["loc"][0]) for e in error.errors() if e["loc"]) or "settings"
        raise AppError(422, ErrorKey.VALIDATION, fields=names) from error
    return {name: getattr(checked, name) for name in values}


def _apply(settings: Settings, values: dict[str, Any]) -> None:
    defaults(settings)  # remember them before the first change
    for name, value in values.items():
        object.__setattr__(settings, name, value)


def _json(values: dict[str, Any]) -> dict[str, Any]:
    return {k: str(v) if isinstance(v, Decimal) else v for k, v in values.items()}


def change_settings(
    session: Session, settings: Settings, changes: dict[str, Any], at: datetime, by: int | None
) -> dict[str, Any]:
    """Validate, apply and keep the changes; returns all editable values."""
    values = _checked(settings, changes)
    _apply(settings, values)
    changed = {k: v for k, v in values.items() if v != defaults(settings)[k]}
    _store(session, SETTINGS_KEY, _json(changed), at, by)
    return current(settings)


def reset_settings(session: Session, settings: Settings, at: datetime, by: int | None) -> None:
    _apply(settings, defaults(settings))
    _store(session, SETTINGS_KEY, {}, at, by)


# --- the knowledge base ---


def change_knowledge(
    session: Session, changes: KnowledgeChanges, at: datetime, by: int | None
) -> None:
    for name, value in changes.parameters.items():
        low, high = PARAMETER_BOUNDS.get(name, (1, 0))
        if not low <= value <= high:
            raise AppError(422, ErrorKey.VALIDATION, fields=name)
    if any(not 0 <= p <= MAX_POINTS for p in changes.points.values()):
        raise AppError(422, ErrorKey.VALIDATION, fields="points")
    rules = original_knowledge_base().rules
    if any(r not in rules or rules[r].topic != "trust" for r in changes.points):
        raise AppError(422, ErrorKey.VALIDATION, fields="points")
    if any(r not in rules for r in changes.disabled):
        raise AppError(422, ErrorKey.VALIDATION, fields="disabled")
    try:
        change_knowledge_base(_without_defaults(changes))
    except ValueError as error:
        raise AppError(422, ErrorKey.VALIDATION, fields="rules") from error
    _store(session, KNOWLEDGE_KEY, _knowledge_json(knowledge_changes()), at, by)


def _without_defaults(changes: KnowledgeChanges) -> KnowledgeChanges:
    """Only what differs from the file, so a later change of the file still counts."""
    original = original_knowledge_base()
    return KnowledgeChanges(
        parameters={
            name: value
            for name, value in changes.parameters.items()
            if original.parameters[name].value != value
        },
        points={
            rule_id: amount
            for rule_id, amount in changes.points.items()
            if rule_id not in original.rules
            or abs(points(original.rules[rule_id].conclusion.atom)) != amount
        },
        disabled=changes.disabled,
    )


def _knowledge_json(changes: KnowledgeChanges) -> dict[str, Any]:
    return {
        "parameters": changes.parameters,
        "points": changes.points,
        "disabled": sorted(changes.disabled),
    }


# --- at start ---


def load(session: Session, settings: Settings) -> None:
    """Apply what admins changed before. A value that no longer fits is left out."""
    row = session.get(AppSetting, SETTINGS_KEY)
    if row and row.value:
        try:
            _apply(settings, _checked(settings, row.value))
        except AppError:
            logger.warning("Ignoring stored rule settings that are no longer valid: %s", row.value)
    row = session.get(AppSetting, KNOWLEDGE_KEY)
    if row and row.value:
        try:
            change_knowledge_base(
                KnowledgeChanges(
                    parameters=row.value.get("parameters", {}),
                    points=row.value.get("points", {}),
                    disabled=frozenset(row.value.get("disabled", ())),
                )
            )
        except ValueError:
            logger.warning("Ignoring stored knowledge-base changes that no longer fit the file")
