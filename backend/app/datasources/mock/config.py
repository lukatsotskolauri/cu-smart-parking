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
class ZoneConfig:
    code: str
    name_ka: str
    name_en: str
    #: Top-left corner on the map, in meters (y grows downwards).
    x: float
    y: float
    capacity: int


@dataclass(frozen=True)
class EntranceConfig:
    code: str
    #: Entrances sit on the main road, so only the position along it is needed.
    x: float


@dataclass(frozen=True)
class MockConfig:
    random_seed: int = 42

    # --- History window: [end - months, end) ---
    history_end: date = date(2026, 12, 20)
    history_months: int = 3
    #: Public holidays: lectures are cancelled and the load is the same as on a weekend.
    holidays: tuple[date, ...] = (date(2026, 10, 14), date(2026, 11, 23))

    # --- Layout (capacities add up to the total spot count) ---
    zones: tuple[ZoneConfig, ...] = (
        ZoneConfig("A", "მთავარი კორპუსი", "Main Building", 0, 0, 90),
        ZoneConfig("B", "ბიბლიოთეკა", "Library", 60, 0, 90),
        ZoneConfig("C", "სპორტული დარბაზი", "Sports Hall", 120, 0, 80),
        ZoneConfig("D", "ბიზნესის სკოლა", "Business School", 20, 72, 80),
        ZoneConfig("E", "ტექნოლოგიების სკოლა", "School of Technology", 80, 72, 80),
        ZoneConfig("F", "სტუდენტური ცენტრი", "Student Center", 140, 72, 80),
    )
    entrances: tuple[EntranceConfig, ...] = (
        EntranceConfig("ENT-1", -20),
        EntranceConfig("ENT-2", 240),
    )
    main_road_y: float = 60
    spots_per_row: int = 15  # each aisle has one row on either side
    spot_width_m: float = 2.5
    spot_depth_m: float = 5.0
    lane_width_m: float = 6.0
    disabled_spot_share: float = 0.05
    staff_spot_share: float = 0.10
    ev_spots_per_zone: int = 3
    #: Share of all spots, split between the zones nearest to an entrance. Right after the
    #: disabled and EV spots, so they are among the best in those zones.
    vip_spot_share: float = 0.05
    vip_zone_count: int = 2

    # --- Users ---
    #: The main demand knob: 610 users fill about 90% of the 500 spots at the weekday peak.
    user_count: int = 610
    #: Students get the remainder.
    role_shares: tuple[tuple[UserRole, float], ...] = (
        (UserRole.STAFF, 0.15),
        (UserRole.DISABLED, 0.05),
        (UserRole.ADMIN, 0.02),
    )
    #: Share of users with an electric car; they prefer EV spots.
    ev_driver_share: float = 0.06
    #: Share of users (not admins) who are VIP members; they prefer VIP spots.
    vip_member_share: float = 0.04
    #: Reserved domain, so synthetic addresses never belong to a real person.
    email_domain: str = "cu.example"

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
    walk_ins_per_workday: tuple[int, int] = (70, 110)
    walk_ins_per_day_off: tuple[int, int] = (5, 15)
    #: Share of workday visitors who arrive in the morning window.
    walk_in_morning_share: float = 0.6
    walk_in_morning_window: tuple[time, time] = (time(8, 30), time(10, 30))
    walk_in_rest_window: tuple[time, time] = (time(10, 30), time(18, 0))
    walk_in_stay_minutes: tuple[int, int] = (30, 240)

    # --- Choosing a spot ---
    #: Free spots a driver compares before picking the closest one. More = near zones fill first.
    spots_compared: int = 80
    #: Random variation in how far a spot feels, in meters. More = zones fill more evenly.
    spot_choice_noise_m: float = 40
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
