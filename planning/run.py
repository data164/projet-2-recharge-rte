"""Publish the plan of a night, then compare it with reality the day after."""

import csv
import hashlib
import os
from datetime import date, datetime, timedelta

from psycopg2.extras import execute_values

from common.clock import QUARTER, cutoff, night_slots, to_paris, to_utc
from common.settings import CONFIG, PUBLISHED
from fleet.simulator import CARS_AT_ONCE, KWH_PER_SLOT, Session
from planning.best import best
from planning.scheduler import Schedule, cheapest, immediate
from quality.gate import run_checks


class Blocked(RuntimeError):
    """The figures are not good enough to publish a plan."""


def read_sessions(cursor, night: date) -> list[Session]:
    cursor.execute("""SELECT car_id, arrival_utc, departure_utc, slots_needed
                      FROM planning.sessions WHERE night = %s ORDER BY car_id""", (night,))
    return [Session(*row) for row in cursor.fetchall()]


def save_schedule(cursor, night: date, scenario: str, schedule: Schedule) -> None:
    cursor.execute("DELETE FROM planning.schedule WHERE night = %s AND scenario = %s", (night, scenario))
    rows = [(night, scenario, car, slot, KWH_PER_SLOT) for car, slots in schedule.items() for slot in slots]
    execute_values(cursor, "INSERT INTO planning.schedule VALUES %s", rows, page_size=5000)


def periods(slots: list[datetime]) -> str:
    """[02:00, 02:15, 04:00] -> "02:00-02:30 04:00-04:15", in Paris time."""
    result = []
    for slot in slots:
        if result and result[-1][1] == slot:
            result[-1][1] = slot + QUARTER
        else:
            result.append([slot, slot + QUARTER])
    return " ".join(f"{to_paris(first):%H:%M}-{to_paris(last):%H:%M}" for first, last in result)


def write_file(night: date, schedule: Schedule) -> None:
    PUBLISHED.mkdir(parents=True, exist_ok=True)
    path = PUBLISHED / f"plan_{night}.csv"
    temporary = path.with_suffix(".tmp")
    with temporary.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["car_id", "charge_paris_time", "energy_kwh"])
        for car, slots in sorted(schedule.items()):
            writer.writerow([car, periods(slots), round(len(slots) * KWH_PER_SLOT, 2)])
    os.replace(temporary, path)


def publish(connection, night: date, mode: str, now=None) -> str:
    """mode "live": tonight, once, before the cars arrive. mode "replay": a past night, can be done again."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT mode FROM planning.published_nights WHERE night = %s", (night,))
        already = cursor.fetchone()
        if already and already[0] == "live":
            return f"{night}: already published, nothing changed"
        if mode == "live" and now < cutoff(night):
            raise Blocked(f"too early to publish the night of {night}, the last measures are not known yet")
        if mode == "live" and now >= to_utc(night, CONFIG["night_start"]):
            raise Blocked(f"too late to publish the night of {night}, the cars are already plugged in")

        checks = run_checks(connection, night)
        for check in checks:
            print(f"{'ok    ' if check.passed else 'FAILED'} {check.name:<60}  {check.measured}")
        if not all(check.passed for check in checks):
            raise Blocked(f"plan of {night} not published")

        sessions, slots = read_sessions(cursor, night), night_slots(night)
        cursor.execute("SELECT slot_utc, forecast_g_per_kwh FROM marts.co2_forecast WHERE night = %s", (night,))
        planned = cheapest(sessions, slots, dict(cursor.fetchall()), CARS_AT_ONCE)
        save_schedule(cursor, night, "immediate", immediate(sessions, slots, CARS_AT_ONCE))
        save_schedule(cursor, night, "planned", planned)
        cursor.execute("""INSERT INTO planning.published_nights (night, mode) VALUES (%s, %s)
                          ON CONFLICT (night) DO UPDATE SET mode = excluded.mode, published_at = now(),
                          co2_fingerprint = NULL""", (night, mode))
        write_file(night, planned)
    return f"{night}: plan published for {len(planned)} cars ({mode})"


def review(connection) -> tuple[list[date], list[date], int]:
    """Once the real CO2 is known, compute the best plan that was possible.

    Returns (nights compared, nights still incomplete, nights computed this time). RTE corrects its figures,
    so a night is computed again when its CO2 has changed, and only then.
    """
    compared, incomplete, computed = [], [], 0
    with connection.cursor() as cursor:
        cursor.execute("SELECT night, co2_fingerprint FROM planning.published_nights ORDER BY night")
        for night, known_fingerprint in cursor.fetchall():
            slots = night_slots(night)
            cursor.execute("SELECT slot_utc, co2_g_per_kwh FROM marts.co2_quarter_hour WHERE slot_utc BETWEEN %s AND %s",
                           (slots[0], slots[-1]))
            real = dict(cursor.fetchall())
            if len(real) < len(slots):
                incomplete.append(night)
                continue
            compared.append(night)
            fingerprint = hashlib.sha256(repr([real[slot] for slot in slots]).encode()).hexdigest()[:16]
            if fingerprint != known_fingerprint:
                save_schedule(cursor, night, "perfect", best(read_sessions(cursor, night), slots, real, CARS_AT_ONCE))
                cursor.execute("UPDATE planning.published_nights SET co2_fingerprint = %s WHERE night = %s", (fingerprint, night))
                computed += 1
    return compared, incomplete, computed


def nights_between(first: date, last: date) -> list[date]:
    return [first + timedelta(days=n) for n in range((last - first).days + 1)]
