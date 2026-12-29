"""Blocking check, between the forecast and the publication.

A plan made from missing or absurd figures would look normal, and nobody would notice. Without a plan, the
cars simply charge when they are plugged in, as today.
"""

from dataclasses import dataclass
from datetime import date, timedelta

from common.clock import cutoff, night_slots, to_paris, utc_now
from common.settings import CONFIG


@dataclass(frozen=True)
class Check:
    name: str
    passed: bool
    measured: str


def run_checks(connection, night: date) -> list[Check]:
    limits = CONFIG["quality"]
    low, high = limits["co2_range"]
    until = cutoff(night)
    since = until - timedelta(days=CONFIG["lookback_days"])
    with connection.cursor() as cursor:
        cursor.execute(
            """SELECT count(*), count(*) FILTER (WHERE co2_g_per_kwh NOT BETWEEN %s AND %s), max(slot_utc)
               FROM marts.co2_quarter_hour WHERE slot_utc >= %s AND slot_utc < %s""",
            (low, high, since, until))
        received, absurd, last = cursor.fetchone()
        cursor.execute(
            "SELECT count(*), coalesce(min(days_used), 0) FROM marts.co2_forecast WHERE night = %s", (night,))
        slots, days_used = cursor.fetchone()

    expected = CONFIG["lookback_days"] * 96
    percent = 100 * received / expected
    # A plan made in advance is late by definition: its age is measured from now, not only from 17:00
    age = (min(until, max(utc_now(), last)) - last) if last else None
    return [
        Check(f"at least {limits['min_complete_percent']} % of the last {CONFIG['lookback_days']} days",
              percent >= limits["min_complete_percent"], f"{received} quarter-hours out of {expected}, {percent:.1f} %"),
        Check(f"CO2 always between {low} and {high} g/kWh", absurd == 0, f"{absurd} absurd values"),
        Check(f"last value less than {limits['max_age_hours']} h old",
              age is not None and age <= timedelta(hours=limits["max_age_hours"]),
              f"last value at {to_paris(last):%d/%m %H:%M}, Paris time" if last else "no value"),
        Check(f"every quarter-hour of the night has {limits['min_values_per_slot']} past values",
              slots == len(night_slots(night)) and days_used >= limits["min_values_per_slot"],
              f"{slots} quarter-hours, at least {days_used} values each"),
    ]
