from datetime import date, datetime

import pytest

from common.clock import cutoff, night_slots, to_paris, to_utc


@pytest.mark.parametrize("night, quarter_hours", [
    (date(2026, 12, 1), 56),
    (date(2026, 3, 28), 52),   # summer time: the hour 02:00-03:00 does not exist
    (date(2026, 10, 24), 60),  # winter time: the hour 02:00-03:00 exists twice
])
def test_length_of_a_night(night, quarter_hours):
    slots = night_slots(night)
    assert len(slots) == len(set(slots)) == quarter_hours
    assert f"{to_paris(slots[0]):%H:%M}" == "18:00"
    assert f"{to_paris(slots[-1]):%H:%M}" == "07:45"


def test_the_hour_of_the_clock_change():
    spring = [f"{to_paris(slot):%H}" for slot in night_slots(date(2026, 3, 28))]
    autumn = [f"{to_paris(slot):%H}" for slot in night_slots(date(2026, 10, 24))]
    assert spring.count("02") == 0
    assert autumn.count("02") == 8


def test_same_paris_time_but_different_utc_time():
    assert to_utc(date(2026, 3, 28), "18:00") == datetime(2026, 3, 28, 17)
    assert to_utc(date(2026, 3, 29), "18:00") == datetime(2026, 3, 29, 16)
    assert cutoff(date(2026, 7, 1)) == datetime(2026, 7, 1, 15)
