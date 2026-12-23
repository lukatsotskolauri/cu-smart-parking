"""Every parameter of the synthetic data generator.

Change a value here and run ``make seed`` again. The same config always produces the same
data: dates are fixed here instead of being derived from the current time.
Rates are fractions (0.08 = 8%); ``(a, b)`` tuples are inclusive ranges.
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from app.core.clock import TBILISI
from app.models import CheckInMethod, UserRole


@dataclass(frozen=True)
class SectionConfig:
    """One aisle of a lot (a row of ``zones``); its geometry is in ``campus.AISLES``."""

    code: str
    name_ka: str
    name_en: str
    spots: int


@dataclass(frozen=True)
class LotConfig:
    code: str
    name_ka: str
    name_en: str
    sections: tuple[SectionConfig, ...]


@dataclass(frozen=True)
class DemoUser:
    """An account of the login page; it has no bookings or lectures yet."""

    full_name: str
    email: str
    password: str
    role: UserRole
    plate_number: str
    is_vip_member: bool = False


@dataclass(frozen=True)
class MockConfig:
    random_seed: int = 42

    # --- History window: [end - months, end) ---
    history_end: date = date(2026, 12, 20)
    history_months: int = 3
    #: Public holidays: lectures are cancelled and the load is the same as on a weekend.
    holidays: tuple[date, ...] = (date(2026, 10, 14), date(2026, 11, 23))

    # --- Layout: the real campus (geometry in campus.py) ---
    #: Spot counts: one spot for every stall painted in the campus picture of the map
    #: (``stalls.py``, ``frontend/src/map/pictureLayout.ts``); the generator checks them.
    lots: tuple[LotConfig, ...] = (
        LotConfig(
            "W",
            "დასავლეთის პარკინგი",
            "West lot",
            (
                SectionConfig("W1", "დასავლეთი, ჩრდილოეთი", "West, north", 25),
                SectionConfig("W2", "დასავლეთი, სამხრეთი", "West, south", 27),
            ),
        ),
        LotConfig(
            "C",
            "ცენტრალური პარკინგი",
            "Central lot",
            (SectionConfig("C1", "ცენტრალური ეზო", "Central yard", 14),),
        ),
        LotConfig(
            "NE",
            "ჩრდილო-აღმოსავლეთის პარკინგი",
            "North-east lot",
            (
                SectionConfig("NE1", "ჩრდ.-აღმ., სამხრეთი", "North-east, south", 33),
                SectionConfig("NE2", "ჩრდ.-აღმ., ჩრდილოეთი", "North-east, north", 33),
            ),
        ),
    )
    spot_width_m: float = 2.5
    spot_depth_m: float = 5.0
    lane_width_m: float = 6.0
    #: A meter walked to the main building counts like this many meters driven when drivers
    #: choose a spot. This is what makes the West lot fill first.
    walking_weight: float = 2.0
    disabled_spot_share: float = 0.05
    staff_spot_share: float = 0.10
    ev_spots_per_zone: int = 1
    #: Share of all spots: the most convenient ones after the disabled spots, by driving
    #: distance plus walking distance (so all in the West lot, near the main door).
    vip_spot_share: float = 0.05

    # --- Users ---
    #: The main demand knob: about 1.2 users per spot fill ~90% of them at the weekday peak.
    user_count: int = 163
    #: Students get the remainder.
    role_shares: tuple[tuple[UserRole, float], ...] = (
        (UserRole.STAFF, 0.15),
        (UserRole.DISABLED, 0.05),
        (UserRole.ADMIN, 0.02),
    )
    #: Share of users with an electric car; they prefer EV spots.
    ev_driver_share: float = 0.06
    #: Share of users (not admins) who are VIP members; they prefer VIP spots.
    vip_member_share: float = 0.08
    #: Reserved domain, so synthetic addresses never belong to a real person.
    email_domain: str = "cu.example"

    #: Accounts of the login page (``DEMO_ACCOUNTS`` in ``frontend/src/pages/LoginPage.tsx`` has
    #: the same emails and passwords). ``user_count`` does not include them.
    demo_users: tuple[DemoUser, ...] = (
        DemoUser(
            "დემო სტუდენტი", "student@cu.example", "student123", UserRole.STUDENT, "DE-001-MO"
        ),
        DemoUser("დემო თანამშრომელი", "staff@cu.example", "staff123", UserRole.STAFF, "DE-002-MO"),
        DemoUser("დემო წევრი", "vip@cu.example", "vip123", UserRole.STUDENT, "DE-003-MO", True),
        DemoUser("დემო ადმინი", "admin@cu.example", "admin123", UserRole.ADMIN, "DE-004-MO"),
    )

    # --- Timetable ---
    lecture_slots: tuple[tuple[time, time], ...] = (
        (time(9, 0), time(10, 20)),
        (time(10, 30), time(11, 50)),
        (time(12, 0), time(13, 20)),
        (time(13, 30), time(14, 50)),
        (time(15, 0), time(16, 20)),
        (time(16, 30), time(17, 50)),
        (time(18, 0), time(19, 20)),
    )
    student_lectures_per_day: tuple[int, int] = (2, 4)
    staff_lectures_per_day: tuple[int, int] = (1, 3)
    #: Weight of each slot being the first lecture of the day. This makes the morning peak.
    first_slot_weights: tuple[float, ...] = (0.72, 0.17, 0.04, 0.03, 0.02, 0.02, 0.0)
    #: Chance of a free slot between two lectures (if the day is long enough).
    gap_rate: float = 0.15
    lecture_cancel_rate: float = 0.02

    # --- Trips ---
    #: Chance that a user drives to campus on a day with lectures.
    drive_rate: float = 0.85
    #: Chance that a user comes on a weekend or holiday (no lectures).
    day_off_visit_rate: float = 0.05
    day_off_visit_start_hours: tuple[int, int] = (10, 15)
    day_off_visit_minutes: tuple[int, int] = (60, 240)
    #: Admins have no lectures; they work office hours.
    office_hours: tuple[time, time] = (time(9, 0), time(18, 0))

    # --- Punctuality: arrival against the booked start, departure against the booked end ---
    #: Most drivers arrive within this many minutes of the booked start, before or after.
    on_time_spread_minutes: int = 5
    early_arrival_rate: float = 0.12
    early_arrival_minutes: tuple[int, int] = (6, 15)
    late_arrival_rate: float = 0.15
    late_arrival_minutes: tuple[int, int] = (6, 25)
    #: The usual departure, in minutes after the booked end (negative: before it).
    departure_offset_minutes: tuple[int, int] = (-12, 4)
    #: Leaves well before the booked end.
    early_departure_rate: float = 0.05
    early_departure_minutes: tuple[int, int] = (20, 75)
    #: Stays beyond the booked end.
    overstay_rate: float = 0.06
    overstay_minutes: tuple[int, int] = (10, 60)

    # --- Bookings ---
    #: Drivers book from this long before their first lecture until this long after the last.
    booking_margin_before_minutes: int = 20
    booking_margin_after_minutes: int = 15
    #: Average share of bookings; each user has their own rate around it.
    no_show_rate: float = 0.08
    #: Concentration of the per-user rates: lower = more difference between users.
    no_show_concentration: float = 20
    #: The spot is released this long after the planned start (first lecture).
    no_show_grace_minutes: int = 15
    cancel_rate: float = 0.05
    leaving_soon_rate: float = 0.15
    leaving_soon_minutes: tuple[int, int] = (10, 20)
    #: Booked shortly before the start instead of 1-3 days ahead.
    last_minute_booking_rate: float = 0.2
    check_in_methods: tuple[tuple[CheckInMethod, float], ...] = (
        (CheckInMethod.QR, 0.45),
        (CheckInMethod.BUTTON, 0.20),
        (CheckInMethod.PLATE, 0.25),
        (CheckInMethod.GEOFENCE, 0.10),
    )

    # --- Walk-ins (no booking) ---
    #: Registered users who park without booking on a given day.
    registered_walk_in_rate: float = 0.08
    #: Anonymous visitors per day.
    walk_ins_per_workday: tuple[int, int] = (12, 18)
    walk_ins_per_day_off: tuple[int, int] = (1, 3)
    #: Share of workday visitors who arrive in the morning window.
    walk_in_morning_share: float = 0.6
    walk_in_morning_window: tuple[time, time] = (time(8, 30), time(10, 30))
    walk_in_rest_window: tuple[time, time] = (time(10, 30), time(18, 0))
    walk_in_stay_minutes: tuple[int, int] = (30, 240)

    # --- Choosing a spot ---
    #: Free spots a driver compares before picking the closest one. More = near zones fill first.
    spots_compared: int = 30
    #: Random variation in how far a spot feels, in meters. More = zones fill more evenly.
    spot_choice_noise_m: float = 25
    #: A user's favourite zone feels this much closer, in meters.
    favourite_zone_bonus_m: float = 15

    # --- Demo ---
    #: Where the virtual clock starts in dev mode: this time on the last workday of the history.
    demo_time: time = time(9, 45)

    @property
    def demo_start(self) -> datetime:
        day = self.history_end - timedelta(days=1)
        while day.weekday() >= 5 or day in self.holidays:
            day -= timedelta(days=1)
        return datetime.combine(day, self.demo_time, tzinfo=TBILISI)

    @property
    def history_start(self) -> date:
        months = self.history_end.year * 12 + self.history_end.month - 1 - self.history_months
        # Day 28 exists in every month, so the result is always valid.
        return date(months // 12, months % 12 + 1, min(self.history_end.day, 28))


DEFAULT_CONFIG = MockConfig()
