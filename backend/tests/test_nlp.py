"""The rule parser of booking requests, in Georgian and English."""

from datetime import date, datetime, time

import pytest

from app.ai.nlp import detect_language, parse_booking
from app.ai.nlp.numbers import words_to_digits
from app.core.clock import TBILISI

#: A Friday morning.
NOW = datetime(2026, 12, 18, 9, 45, tzinfo=TBILISI)
TODAY, TOMORROW, AFTER = date(2026, 12, 18), date(2026, 12, 19), date(2026, 12, 20)
SAT, SUN, MON, TUE, WED, THU = (date(2026, 12, d) for d in (19, 20, 21, 22, 23, 24))
NEXT_FRI = date(2026, 12, 25)


def check(text, *, day=None, at=None, minutes=None, **expected):
    result = parse_booking(text, NOW)
    got = {
        "day": result.date,
        "at": result.start_time.strftime("%H:%M") if result.start_time else None,
        "minutes": result.duration_minutes,
    }
    wanted = {"day": day, "at": at, "minutes": minutes}
    assert got == wanted, (text, result)
    for name, value in expected.items():
        assert getattr(result, name) == value, (text, name, result)
    return result


KA = [
    ("ხვალ 11-ზე 2 საათით მინდა ადგილი", TOMORROW, "11:00", 120, {}),
    ("ზეგ დილის 9-დან ნახევარი საათით", AFTER, "09:00", 30, {}),
    ("ორშაბათს 14:30-ზე, B ზონაში", MON, "14:30", None, {"zone": "B", "missing": ["duration"]}),
    ("დღეს საღამოს 6-ზე ერთი საათით", TODAY, "18:00", 60, {}),
    ("VIP ადგილი ხვალ 10-ზე 3 საათით", TOMORROW, "10:00", 180, {"spot_type": "vip"}),
    # "Half of the tenth": 9:30, not 10:30.
    ("ხვალ ათის ნახევარზე საათნახევრით", TOMORROW, "09:30", 90, {}),
    ("შშმ ადგილი ხვალ თერთმეტზე ორი საათით", TOMORROW, "11:00", 120, {"spot_type": "disabled"}),
    ("ხუთშაბათს ცხრიდან თორმეტამდე ცენტრალურ ეზოში", THU, "09:00", 180, {"lot": "central"}),
    ("ახლა 3 საათით", TODAY, "09:45", 180, {"starts_now": True}),
    ("25 დეკემბერს 10-ზე 1 საათი და 30 წუთით", NEXT_FRI, "10:00", 90, {}),
    ("შაბათს საღამოს 7 საათზე 2 სთ", SAT, "19:00", 120, {}),
    ("სამშაბათს ორნახევარი საათით 10-დან", TUE, "10:00", 150, {}),
    ("რა ღირს 2 საათი?", TODAY, "09:45", 120, {"intent": "price", "missing": []}),
    ("რამდენი ღირს VIP ადგილი 4 საათით?", TODAY, "09:45", 240, {"intent": "price"}),
    # Today is Friday: "next Friday" is a week away, plain "Friday" is today.
    ("მომავალ პარასკევს 9-დან 11-მდე", NEXT_FRI, "09:00", 120, {}),
    ("პარასკევს 15:00-ზე 1 საათით", TODAY, "15:00", 60, {}),
    ("ხვალ 2-ზე 45 წუთით", TOMORROW, "14:00", 45, {"assumed": ["pm"]}),
    ("ელექტრომობილის ადგილი ზეგ 8:15-ზე 2 საათით", AFTER, "08:15", 120, {"spot_type": "ev"}),
    ("W1 სექციაში ხვალ 12-ზე 1 საათით", TOMORROW, "12:00", 60, {"zone": "W1"}),
    ("დასავლეთის ეზოში ხვალ შუადღეს ორი საათით", TOMORROW, "12:00", 120, {"lot": "west"}),
    ("კვირას ღამის 10-ზე ერთი საათით", SUN, "22:00", 60, {}),
    ("ხვალ 9 საათიდან 11 საათამდე", TOMORROW, "09:00", 120, {}),
    ("დილის 9-დან საღამოს 6-მდე", TOMORROW, "09:00", 540, {"assumed": ["date"]}),
    ("ხვალ 11-ზე", TOMORROW, "11:00", None, {"missing": ["duration"]}),
    ("მინდა ადგილი", None, None, None, {"missing": ["date", "start_time", "duration"]}),
]

EN = [
    ("tomorrow at 11 for 2 hours", TOMORROW, "11:00", 120, {}),
    ("next Monday 9am, zone C, 90 minutes", MON, "09:00", 90, {"zone": "C"}),
    ("today 3pm for half an hour", TODAY, "15:00", 30, {}),
    ("how much for 2 hours?", TODAY, "09:45", 120, {"intent": "price"}),
    (
        "I need a spot in zone W1 at 2 for an hour and a half",
        TODAY,
        "14:00",
        90,
        {"zone": "W1", "assumed": ["pm", "date"]},
    ),
    ("book an EV charger tomorrow 8:15 for 45 minutes", TOMORROW, "08:15", 45, {"spot_type": "ev"}),
    (
        "how much is a vip spot for 3 hours tomorrow at 10?",
        TOMORROW,
        "10:00",
        180,
        {"intent": "price", "spot_type": "vip"},
    ),
    ("on Dec 24th at noon for 2 hours", THU, "12:00", 120, {}),
    ("friday from 9:30 to 11 in the north-east lot", TODAY, "09:30", 90, {"lot": "north_east"}),
    ("tomorrow 11 2 hours", TOMORROW, "11:00", 120, {"assumed": ["time"]}),
    ("a spot in the west lot from 10 to 2", TODAY, "10:00", 240, {"lot": "west"}),
    ("day after tomorrow at 9 in the morning for one hour", AFTER, "09:00", 60, {}),
    ("tonight at 7 for 2h", TODAY, "19:00", 120, {}),
    ("next friday 14:00-16:00", NEXT_FRI, "14:00", 120, {}),
    ("Wednesday half past nine for 3 hours", WED, "09:30", 180, {}),
    ("this afternoon at 4 for 30 minutes", TODAY, "16:00", 30, {}),
    (
        "accessible spot tomorrow at 10 for 1.5 hours",
        TOMORROW,
        "10:00",
        90,
        {"spot_type": "disabled"},
    ),
    ("2026-12-28 at 08:00 for 4 hours", date(2026, 12, 28), "08:00", 240, {}),
    (
        "what's the price of a regular spot for two and a half hours?",
        TODAY,
        "09:45",
        150,
        {"intent": "price", "spot_type": "regular"},
    ),
    ("now for 1 hour", TODAY, "09:45", 60, {"starts_now": True}),
    ("staff parking on Monday from 8am to 1pm", MON, "08:00", 300, {"spot_type": "staff"}),
    ("tomorrow at quarter to ten for an hour", TOMORROW, "09:45", 60, {}),
    ("tomorrow at 11", TOMORROW, "11:00", None, {"missing": ["duration"]}),
    ("hello", None, None, None, {"missing": ["date", "start_time", "duration"]}),
]


@pytest.mark.parametrize(("text", "day", "at", "minutes", "expected"), KA)
def test_georgian(text, day, at, minutes, expected):
    result = check(text, day=day, at=at, minutes=minutes, **expected)
    assert result.language == "ka"


@pytest.mark.parametrize(("text", "day", "at", "minutes", "expected"), EN)
def test_english(text, day, at, minutes, expected):
    result = check(text, day=day, at=at, minutes=minutes, **expected)
    assert result.language == "en"


def test_there_are_enough_cases():
    assert len(KA) >= 20 and len(EN) >= 20


@pytest.mark.parametrize(
    ("text", "language"),
    [("VIP ადგილი", "ka"), ("zone C ხვალ 10-ზე", "ka"), ("tomorrow", "en"), ("12:30", "en")],
)
def test_detect_language(text, language):
    assert detect_language(text) == language


@pytest.mark.parametrize(
    ("words", "digits"),
    [
        ("თერთმეტზე", "11-ზე"),
        ("ცხრიდან", "9-იდან"),
        ("ორი საათით", "2 საათით"),
        ("ათის ნახევარზე", "10-ის ნახევარზე"),
        ("ორნახევარი საათით", "2.5 საათით"),
        ("ორშაბათს", "ორშაბათს"),  # Monday, not "two"
        ("ერთად", "ერთად"),  # together, not "one"
        ("eleven twenty-five", "11 25"),
    ],
)
def test_number_words(words, digits):
    assert words_to_digits(words) == digits


def test_a_complete_request_is_confident_and_a_vague_one_is_not():
    assert parse_booking("ხვალ 11-ზე 2 საათით", NOW).confidence == 1.0
    assert parse_booking("blah blah", NOW).confidence < 0.2
    assert parse_booking("მინდა ადგილი", NOW).confidence < 0.5


def test_guesses_and_unknown_words_lower_the_confidence():
    sure = parse_booking("tomorrow at 11 for 2 hours", NOW).confidence
    guessed = parse_booking("tomorrow 11 2 hours", NOW).confidence
    noisy = parse_booking("tomorrow at 11 for 2 hours with my purple bicycle", NOW)
    assert guessed < sure and noisy.confidence < sure
    assert {"purple", "bicycle"} <= set(noisy.unknown)


def test_what_was_found_is_reported():
    found = {f.field: f.text for f in parse_booking("ხვალ 11-ზე 2 საათით", NOW).found}
    assert found == {"date": "ხვალ", "time": "11-ზე", "duration": "2 საათით"}


def test_a_time_already_past_today_without_a_day_is_tomorrow():
    assert parse_booking("at 9am for an hour", NOW).date == TOMORROW
    assert parse_booking("at 10am for an hour", NOW).date == TODAY


def test_a_range_over_midnight():
    result = parse_booking("tomorrow from 10pm to 1am", NOW)
    assert (result.start_time, result.duration_minutes) == (time(22), 180)


def test_in_zone_is_not_a_zone_code():
    assert parse_booking("a spot in zone C tomorrow", NOW).zone == "C"
    assert parse_booking("is there a free spot in any zone", NOW).zone is None
