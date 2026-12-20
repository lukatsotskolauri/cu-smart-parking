from datetime import datetime, timedelta

import pytest

from app.core.clock import TBILISI, VirtualClock


class FakeReal:
    def __init__(self, t: datetime) -> None:
        self.t = t

    def __call__(self) -> datetime:
        return self.t


START = datetime(2026, 9, 1, 9, 0, tzinfo=TBILISI)


@pytest.fixture
def real():
    return FakeReal(START)


def test_follows_real_time_by_default(real):
    clock = VirtualClock(real_time_fn=real)
    real.t += timedelta(minutes=5)
    assert clock.now() == START + timedelta(minutes=5)


def test_speed_fast_forwards(real):
    clock = VirtualClock(real_time_fn=real, speed=60)
    real.t += timedelta(minutes=1)
    assert clock.now() == START + timedelta(hours=1)


def test_freeze_and_advance(real):
    clock = VirtualClock(real_time_fn=real)
    clock.set_speed(0)
    real.t += timedelta(hours=3)
    assert clock.now() == START
    assert clock.advance(30) == START + timedelta(minutes=30)
    assert clock.now() == START + timedelta(minutes=30)


def test_set_jumps_and_keeps_speed(real):
    clock = VirtualClock(real_time_fn=real, speed=60)
    target = datetime(2026, 10, 7, 8, 30, tzinfo=TBILISI)
    clock.set(target)
    real.t += timedelta(minutes=1)
    assert clock.now() == target + timedelta(hours=1)


def test_set_requires_aware(real):
    clock = VirtualClock(real_time_fn=real)
    with pytest.raises(ValueError):
        clock.set(datetime(2026, 1, 1))  # noqa: DTZ001


def test_now_is_in_tbilisi(real):
    assert VirtualClock(real_time_fn=real).now().utcoffset() == timedelta(hours=4)


def test_reset_without_start_returns_to_real_time(real):
    clock = VirtualClock(real_time_fn=real, speed=0)
    clock.advance(600)
    real.t += timedelta(minutes=5)
    clock.reset()
    assert clock.now() == START + timedelta(minutes=5)
    assert clock.speed == 1


def test_negative_speed_rejected(real):
    with pytest.raises(ValueError):
        VirtualClock(real_time_fn=real).set_speed(-1)
