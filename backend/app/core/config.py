from datetime import time
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_JWT_SECRET = "dev-only-secret-change-me-in-production"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"), env_file_encoding="utf-8", extra="ignore"
    )

    app_name: str = "Caucasus University Parking System"
    version: str = "0.1.0"
    #: "dev" enables /api/dev/* and `make seed`; set APP_ENV=prod for a real deployment.
    app_env: Literal["dev", "prod"] = "dev"
    #: Every signed-in user may run the simulator (a presentation). Default: in dev mode only.
    demo_mode: bool | None = None
    database_url: str = "postgresql+psycopg://parking:parking@localhost:5433/parking"
    data_source: str = "mock"
    timezone: str = "Asia/Tbilisi"
    cors_origins: str = "http://localhost:5173"

    # --- Auth ---
    #: Signs login and QR tokens. Must be replaced outside dev mode.
    jwt_secret: str = DEV_JWT_SECRET
    #: Real time, not virtual: moving the demo clock must not log anyone out.
    access_token_hours: int = 12

    # --- Booking rules ---
    booking_max_hours: int = 6
    booking_max_per_day: int = Field(3, ge=1)
    #: Peak hours on workdays: low trust scores are restricted, high ones pick first.
    peak_start: time = time(9, 0)
    peak_end: time = time(13, 0)
    #: A start this far in the past still counts as "now" (slow networks, fast demo clocks).
    booking_start_tolerance_minutes: int = 1
    check_in_early_minutes: int = 15
    #: No check-in this long after the start: no-show, the spot is freed.
    no_show_grace_minutes: int = 15
    #: No check-in this long after the start: remind the driver (must be below the grace).
    check_in_reminder_minutes: int = 10
    #: Length offered by the "Extend" button of the reminder.
    reminder_extend_minutes: int = 15
    #: No check-out this long after the end: automatic check-out.
    auto_check_out_minutes: int = 15
    # --- Lecture schedule ---
    #: A booking for a lecture starts this long before it and ends this long after it.
    lecture_booking_before_minutes: int = Field(20, ge=0, le=120)
    lecture_booking_after_minutes: int = Field(10, ge=0, le=120)
    #: Suggestions and cancellation notices look this many days ahead.
    schedule_days_ahead: int = Field(7, ge=1, le=28)
    #: The assistant answers with at most this many recommendations.
    agent_max_recommendations: int = Field(3, ge=1, le=10)

    #: How often the background jobs look at the virtual clock, in real seconds.
    job_interval_seconds: float = 1.0

    # --- Prices (GEL); the time bands are in the table ``tariffs`` ---
    #: Every started unit of this many minutes is charged.
    billing_unit_minutes: int = Field(15, ge=1, le=60)
    #: Added to the band price for every hour after the booked end; 0 turns it off.
    overtime_surcharge_per_hour: Decimal = Field(Decimal("1.00"), ge=0)
    #: Charged when a booking becomes a no-show; 0 turns it off.
    no_show_fee: Decimal = Field(Decimal("3.00"), ge=0)

    # --- Punctuality ---
    #: Arriving or leaving within this many minutes of the booked time counts as on time.
    punctuality_tolerance_minutes: int = Field(5, ge=0)

    # --- Spot search ---
    #: How much busy zones count against a route (0 = only the distance matters). With 1, a
    #: meter in a completely full zone costs as much as two on a free road.
    search_congestion_weight: float = Field(0.5, ge=0)
    #: A meter walked from the spot to the main building costs like this many meters driven.
    search_walking_weight: float = Field(2.0, ge=0)

    # --- Zone balancing ---
    #: No zone is filled above this share while another zone has space.
    zone_load_limit: float = Field(0.9, gt=0, le=1)

    # --- Machine learning ---
    #: Where ``make train`` writes the models, and the API reads them.
    ml_models_dir: Path = Path(__file__).resolve().parents[2] / "models"

    # --- Natural language ---
    #: Ask Claude when the rule parser is less sure than ``nlp_llm_threshold``. Needs the
    #: ``llm`` extra and credentials; off, the rules answer alone.
    nlp_llm_fallback: bool = False
    nlp_llm_threshold: float = Field(0.5, ge=0, le=1)
    nlp_llm_model: str = "claude-opus-5-5"

    # --- Plate recognition ---
    #: Use EasyOCR when it is installed (the ``ocr`` extra); the own CNN reads plates otherwise.
    plate_easyocr: bool = True
    plate_max_megabytes: int = Field(10, ge=1)

    # --- Live updates (/ws/occupancy), in real seconds ---
    #: How often the spot statuses are compared while somebody watches the map.
    live_interval_seconds: float = 0.4
    #: Longest silence on a healthy connection. The frontend reconnects after 15 seconds.
    live_heartbeat_seconds: float = 5.0

    @model_validator(mode="after")
    def _check(self) -> Self:
        if not self.is_dev and self.jwt_secret == DEV_JWT_SECRET:
            raise ValueError("JWT_SECRET must be set when APP_ENV is not 'dev'")
        if not 0 < self.check_in_reminder_minutes < self.no_show_grace_minutes:
            raise ValueError("CHECK_IN_REMINDER_MINUTES must be between 0 and the grace period")
        if self.peak_end <= self.peak_start:
            raise ValueError("PEAK_END must be after PEAK_START")
        return self

    @property
    def is_dev(self) -> bool:
        return self.app_env == "dev"

    @property
    def is_demo(self) -> bool:
        return self.is_dev if self.demo_mode is None else self.demo_mode

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
