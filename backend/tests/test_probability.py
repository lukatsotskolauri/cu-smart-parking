"""The probability models, without a database."""

from dataclasses import replace
from datetime import date, datetime, timedelta
from itertools import product
from math import log

import pytest

from app.ai.probability import chance as chance_module
from app.ai.probability.chance import Delays, chance_free, train, within
from app.ai.probability.evaluation import evaluate
from app.ai.probability.free_soon import (
    ARRIVALS,
    HORIZONS,
    SPOT_TYPES,
    STEP_7_FREED_FEATURES,
    STEP_7_TAKEN_FEATURES,
    arrival_of,
    freed_samples,
    taken_samples,
)
from app.ai.probability.history import (
    PHASES,
    Reservation,
    SpotHistory,
    Timetable,
    Visit,
    days_between,
)
from app.ai.probability.hmm import HiddenMarkovModel
from app.ai.probability.naive_bayes import NaiveBayes
from app.ai.probability.spot_hmm import (
    STATES,
    SYMBOLS,
    day_steps,
    observe,
    steps_until,
    true_state,
)
from app.core.clock import TBILISI

DAY = date(2026, 10, 7)  # a Wednesday
GRACE = timedelta(minutes=15)


def at(clock: str, day: date = DAY) -> datetime:
    return datetime.fromisoformat(f"{day}T{clock}").replace(tzinfo=TBILISI)


# --- Naive Bayes ---


@pytest.fixture
def bayes():
    model = NaiveBayes({"sky": ("sun", "rain", "snow"), "wind": (False, True)})
    model.add({"sky": "sun", "wind": False}, True, times=8)
    model.add({"sky": "rain", "wind": True}, False, times=2)
    return model


def test_laplace_smoothing(bayes):
    assert bayes.likelihood("sky", "sun", True) == pytest.approx((8 + 1) / (8 + 3))
    # Never seen, but not impossible.
    assert bayes.likelihood("sky", "snow", True) == pytest.approx(1 / 11)
    assert bayes.prior() == pytest.approx(9 / 12)
    assert 0 < bayes.probability({"sky": "snow", "wind": True}) < 1


def test_likelihoods_sum_to_one(bayes):
    for feature, options in bayes.values.items():
        for answer in (True, False):
            total = sum(bayes.likelihood(feature, value, answer) for value in options)
            assert total == pytest.approx(1)


def test_posterior_is_bayes_rule(bayes):
    x = {"sky": "rain", "wind": False}
    yes = 9 / 12 * (1 / 11) * (9 / 10)
    no = 3 / 12 * (3 / 5) * (1 / 4)
    assert bayes.probability(x) == pytest.approx(yes / (yes + no))
    evidence = {e.feature: e for e in bayes.evidence(x)}
    assert (evidence["sky"].yes_count, evidence["sky"].no_count) == (0, 2)


def test_without_data_everything_is_even():
    model = NaiveBayes({"sky": ("sun", "rain")})
    assert model.probability({"sky": "sun"}) == pytest.approx(0.5)
    with pytest.raises(ValueError, match="unknown value"):
        model.probability({"sky": "fog"})


# --- HMM ---


@pytest.fixture
def hmm():
    sequences = [
        [("a", "x"), ("a", "x"), ("b", "y"), ("b", "z")],
        [("b", "y"), ("a", "x"), ("a", "z")],
    ]
    return HiddenMarkovModel.estimate(("a", "b"), ("x", "y", "z"), sequences)


def test_hmm_rows_sum_to_one(hmm):
    for row in (hmm.initial, *hmm.transition, *hmm.emission):
        assert sum(row) == pytest.approx(1)
        assert min(row) > 0  # smoothed
    # a->a twice and a->b once, plus one each.
    assert hmm.transition[0] == pytest.approx((3 / 5, 2 / 5))


def brute_force(model, observations):
    """The probability of every path of states together with the observations."""
    size = range(len(model.states))
    symbols = [model.symbols.index(o) for o in observations]
    for path in product(size, repeat=len(symbols)):
        p = model.initial[path[0]]
        for a, b in zip(path, path[1:], strict=False):
            p *= model.transition[a][b]
        for state, symbol in zip(path, symbols, strict=True):
            p *= model.emission[state][symbol]
        yield path, p


@pytest.mark.parametrize("text", ["x", "xyz", "zzyxy", "yyyxxz"])
def test_forward_and_viterbi_match_brute_force(hmm, text):
    paths = dict(brute_force(hmm, text))
    total = sum(paths.values())
    beliefs = hmm.forward(text)
    assert all(sum(b) == pytest.approx(1) for b in beliefs)
    for state in range(2):
        expected = sum(p for path, p in paths.items() if path[-1] == state) / total
        assert beliefs[-1][state] == pytest.approx(expected)

    found = tuple(hmm.states.index(s) for s in hmm.viterbi(text))
    assert log(paths[found]) == pytest.approx(log(max(paths.values())))


def test_prediction_stays_a_distribution(hmm):
    belief = hmm.predict([1.0, 0.0], steps=50)
    assert sum(belief) == pytest.approx(1)
    assert hmm.predict([0.3, 0.7], steps=0) == [0.3, 0.7]
    assert hmm.forward([]) == [] and hmm.viterbi([]) == []


# --- history and observations ---

VISIT = Visit(
    enter=at("09:02"),
    exit=at("11:40"),
    announced_at=at("11:23"),
    leaving_at=at("11:38"),
    booking_end=at("12:00"),
)
SPOT = SpotHistory(
    1, "A", (VISIT,), (Reservation(7, at("08:00"), at("09:00"), at("12:00"), at("09:02")),)
)


def test_as_of_hides_the_future():
    past = SPOT.as_of(at("10:00"))
    assert past.visits == (replace(VISIT, exit=None, announced_at=None, leaving_at=None),)
    assert SPOT.as_of(at("09:01")).visits == ()
    assert SPOT.as_of(at("09:01")).reservations[0].closed_at is None
    assert SPOT.as_of(at("07:59")).reservations == ()
    assert SPOT.as_of(at("12:00")) == SPOT


def test_observations_report_news_once():
    moments = day_steps(DAY, TBILISI)
    assert len(moments) == 144
    seen = {f"{m:%H:%M}": observe(SPOT, m) for m in moments}
    assert set(seen.values()) <= set(SYMBOLS)
    news = {k: v for k, v in seen.items() if v not in ("empty", "nothing_new", "booked")}
    assert news == {
        "09:05": "arrived",
        "10:05": "parked_1h",
        "11:25": "announced",
        "11:30": "booking_ending",
        "11:40": "left",
    }
    assert seen["08:55"] == "empty" and seen["09:00"] == "booked"


def test_observations_do_not_use_the_future():
    for moment in day_steps(DAY, TBILISI):
        assert observe(SPOT.as_of(moment), moment) == observe(SPOT, moment)


def test_true_states():
    states = [true_state(SPOT, at(t)) for t in ("08:30", "09:30", "11:24", "11:25", "11:40")]
    assert states == ["free", "occupied", "occupied", "leaving_soon", "free"]


def test_live_steps_end_now():
    assert steps_until(at("09:47"))[-1] == at("09:47")
    assert steps_until(at("09:47"))[0] > at("08:00")
    assert steps_until(at("07:00")) == [at("07:00")]


def test_lecture_phases():
    timetable = Timetable({2: (620, 710)}, frozenset({date(2026, 10, 14)}))  # 10:20, 11:50
    times = ["08:00", "09:40", "10:00", "10:05", "10:20", "10:39", "10:40", "12:10"]
    phases = [timetable.phase(at(t)) for t in times]
    assert phases == [
        "60+", "30-60", "15-30", "0-15", "just_ended", "just_ended", "60+", "none"
    ]  # fmt: skip
    assert timetable.phase(at("10:00", date(2026, 10, 14))) == "none"  # a holiday
    assert timetable.phase(at("10:00", date(2026, 10, 8))) == "none"  # no lectures
    assert set(phases) <= set(PHASES)


# --- the chance ---


def visit_on(day: date, **known) -> Visit:
    """Leaves 5 minutes before the end of the booking, or at 11:00."""
    return Visit(enter=at("09:00", day), exit=at("11:00", day), **known)


@pytest.fixture(scope="module")
def models():
    days = days_between(date(2026, 8, 1), DAY)
    histories = [
        SpotHistory(
            n,
            "A",
            tuple(
                visit_on(
                    day,
                    booking_end=at("11:05", day) if n < 4 else None,
                    announced_at=at("10:45", day) if n == 0 else None,
                    leaving_at=at("11:00", day) if n == 0 else None,
                )
                for day in days
            ),
            tuple(
                # One in five is a no-show in the afternoon.
                Reservation(
                    1,
                    at("08:00", day),
                    at("15:00", day),
                    at("16:00", day),
                    at("15:15", day),
                    was_no_show=day.toordinal() % 5 == 0,
                )
                for day in days
            )
            if n == 5
            else (),
        )  # fmt: skip
        for n in range(6)
    ]
    timetable = Timetable({n: (660,) for n in range(5)})  # 11:00
    return train(histories, timetable, ["A", "B"], days, TBILISI)


def ask(models, now, when, visits=(), reservations=(), user_id=None):
    history = SpotHistory(9, "A", tuple(visits), tuple(reservations))
    found = chance_free(models, history, at(now), at(when), grace=GRACE, user_id=user_id)
    assert 0 <= found.probability <= 1
    return found


def test_trained_matrices_are_distributions(models):
    hmm = models.hmm
    assert hmm.states == STATES and hmm.symbols == SYMBOLS
    for row in (hmm.initial, *hmm.transition, *hmm.emission):
        assert sum(row) == pytest.approx(1)


def test_an_empty_spot_is_probably_free(models):
    found = ask(models, "13:00", "13:15")
    assert found.probability > 0.95
    assert (found.car_gone, found.booking_gone) == (None, None)


def test_the_night_is_learned_too(models):
    assert ask(models, "23:00", "23:15").probability > 0.95
    assert ask(models, "03:00", "05:00").probability > 0.95


def test_the_booking_of_the_parked_car_matters(models):
    parked = Visit(enter=at("09:00"), booking_end=at("11:05"))
    assert ask(models, "10:00", "10:30", [parked]).probability < 0.1
    assert ask(models, "10:00", "11:10", [parked]).probability > 0.9


def test_announcing_raises_the_chance(models):
    parked = Visit(enter=at("09:00"), booking_end=at("14:05"))
    announced = replace(parked, announced_at=at("10:00"), leaving_at=at("10:10"))
    before = ask(models, "10:00", "10:15", [parked]).probability
    assert ask(models, "10:00", "10:15", [announced]).probability > max(0.9, before)
    # Before the stated time the car is still there.
    assert ask(models, "10:00", "10:05", [announced]).probability < 0.1


def test_without_a_plan_both_models_are_used(models, monkeypatch):
    walk_in = Visit(enter=at("09:00"))
    both = ask(models, "10:50", "11:05", [walk_in]).probability
    monkeypatch.setattr(chance_module, "hmm_free", lambda *_: 0.0)
    assert ask(models, "10:50", "11:05", [walk_in]).probability < both


def test_other_peoples_bookings(models):
    booking = Reservation(1, at("08:00"), at("10:00"), at("12:00"))
    assert ask(models, "09:50", "10:05", reservations=[booking]).probability < 0.05
    # After the grace period only a no-show makes it free.
    later = ask(models, "09:50", "10:20", reservations=[booking])
    assert later.probability == pytest.approx(models.no_show_rate, abs=0.02)
    assert ask(models, "09:50", "12:30", reservations=[booking]).probability > 0.9
    # It is not an obstacle for the driver who made it, nor before it starts.
    assert ask(models, "09:50", "10:05", reservations=[booking], user_id=1).probability == 1
    assert ask(models, "09:30", "09:45", reservations=[booking]).booking_gone is None


def test_the_future_is_not_used(models):
    """The mock history already contains when the car will leave."""
    known = Visit(enter=at("09:00"), exit=at("10:01"), announced_at=at("09:59"))
    unknown = Visit(enter=at("09:00"))
    assert ask(models, "09:50", "10:05", [known]) == ask(models, "09:50", "10:05", [unknown])


def test_delays():
    delays = Delays(range(-20, 20))
    assert delays.gone_by(-0.5) == pytest.approx((20 + 1) / (40 + 2))
    # Of the 20 that were still there at -0.5, 10 left by 9.
    assert delays.gone_by(9, still_there_at=-0.5) == pytest.approx((10 + 1) / (20 + 2))
    assert delays.gone_by(30, still_there_at=15) is None  # too few cases


def test_chance_between_the_horizons():
    assert within(0.2, 0.4, 15) == pytest.approx(0.2)
    assert within(0.2, 0.4, 30) == pytest.approx(0.4)
    assert within(0.2, 0.4, 0) == 0
    values = [within(0.2, 0.4, m) for m in range(0, 181, 5)]
    assert values == sorted(values) and values[-1] < 1


def test_freed_samples():
    timetable = Timetable({2: (660,)})
    samples = freed_samples([SPOT], [DAY], timetable, TBILISI)
    for horizon in HORIZONS:
        # Every ten minutes from 09:10 to 11:30.
        assert samples[horizon].total() == 15
        left = sum(n for (_, answer), n in samples[horizon].items() if answer)
        assert left == (1 if horizon == 15 else 3)
    announced = {c.leaving_soon for c, _ in samples[15]}
    assert announced == {False, True}


# --- spot types and punctuality (Step 7.1) ---


def test_model_and_database_know_the_same_spot_types():
    from app.models import SpotType

    assert set(SPOT_TYPES) == {t.value for t in SpotType}


@pytest.mark.parametrize(
    ("minutes", "verdict"),
    [(-6, "early"), (-5, "on_time"), (0, "on_time"), (5, "on_time"), (6, "late"), (25, "late")],
)
def test_arrival_against_the_booked_start(minutes, verdict):
    start = at("09:00")
    visit = Visit(enter=start + timedelta(minutes=minutes), booking_start=start)
    assert arrival_of(visit, tolerance=5) == verdict
    assert arrival_of(Visit(enter=start)) == "no_booking"
    assert set(ARRIVALS) >= {verdict, "no_booking"}


def test_arrival_follows_the_tolerance():
    start = at("09:00")
    visit = Visit(enter=start + timedelta(minutes=8), booking_start=start)
    assert arrival_of(visit, tolerance=5) == "late"
    assert arrival_of(visit, tolerance=10) == "on_time"


def test_freed_samples_know_the_type_and_the_arrival():
    late = Visit(
        enter=at("09:07"), exit=at("10:00"), booking_start=at("09:00"), booking_end=at("10:00")
    )
    vip = SpotHistory(1, "A", (late,), spot_type="vip")
    samples = freed_samples([vip], [DAY], Timetable(), TBILISI, tolerance=5)
    assert {(c.spot_type, c.arrival) for c, _ in samples[15]} == {("vip", "late")}
    on_time = freed_samples([vip], [DAY], Timetable(), TBILISI, tolerance=10)
    assert {c.arrival for c, _ in on_time[15]} == {"on_time"}


def busy_and_quiet_spots():
    """Regular spots are taken every morning, VIP spots never."""
    days = days_between(date(2026, 8, 1), DAY)
    regular = [
        SpotHistory(n, "A", tuple(visit_on(day) for day in days), spot_type="regular")
        for n in range(4)
    ]
    vip = [SpotHistory(10 + n, "A", spot_type="vip") for n in range(4)]
    return days, regular + vip


def test_taken_samples_are_counted_by_spot_type():
    days, histories = busy_and_quiet_spots()
    # Sampled every 20 minutes: only 08:40 + 30 minutes reaches the arrival at 09:00.
    samples = taken_samples(histories, days[-3:], Timetable(), TBILISI)[30]
    taken = {t: sum(n for (c, yes), n in samples.items() if yes and c.spot_type == t)
             for t in ("regular", "vip")}  # fmt: skip
    assert taken["regular"] > 0 and taken["vip"] == 0


def test_spot_types_change_the_chance_of_being_taken():
    days, histories = busy_and_quiet_spots()
    timetable = Timetable({n: (660,) for n in range(5)})
    models = train(histories, timetable, ["A"], days, TBILISI)

    def not_taken(spot_type):
        history = SpotHistory(99, "A", spot_type=spot_type)
        return chance_free(models, history, at("08:50"), at("09:20"), grace=GRACE).not_taken

    assert not_taken("vip") > 0.9 > not_taken("regular")
    # Without the type, as in Step 7, both look the same.
    old = train(
        histories,
        timetable,
        ["A"],
        days,
        TBILISI,
        freed_features=STEP_7_FREED_FEATURES,
        taken_features=STEP_7_TAKEN_FEATURES,
    )
    vip, regular = (SpotHistory(99, "A", spot_type=t) for t in ("vip", "regular"))
    assert chance_free(old, vip, at("08:50"), at("09:20"), grace=GRACE) == chance_free(
        old, regular, at("08:50"), at("09:20"), grace=GRACE
    )


def test_the_arrival_of_a_walk_in_and_a_booked_car_differ(models):
    """In the fixture only cars with a booking leave in time; the Bayes model sees the arrival."""
    conditions = dict(weekday=2, hour=10, half_hour=21, lecture="30-60", leaving_soon=False,
                      zone="A", spot_type="regular")  # fmt: skip
    booked = models.freed.by_horizon[15].probability(conditions | {"arrival": "on_time"})
    walk_in = models.freed.by_horizon[15].probability(conditions | {"arrival": "no_booking"})
    assert booked != walk_in


# --- evaluation ---


def test_evaluation():
    report = evaluate([(0.9, True, 9), (0.9, False, 1), (0.1, False, 10)])
    assert report.count == 20
    assert report.accuracy == pytest.approx(0.95)
    assert report.brier == pytest.approx((9 * 0.01 + 0.81 + 10 * 0.01) / 20)
    assert report.calibration_error == pytest.approx(0.05)
    assert [(b.count, b.observed) for b in report.bins] == [(10, 0.0), (10, 0.9)]
    with pytest.raises(ValueError):
        evaluate([])
