"""The 200 cars of a night. Simulated: each night depends only on the seed and on its date."""

import math
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from random import Random

from psycopg2.extras import execute_values

from common.clock import cutoff, night_slots, to_paris, to_utc
from common.settings import CONFIG

KWH_PER_SLOT = CONFIG["charger_kw"] / 4
CARS_AT_ONCE = int(CONFIG["site_limit_kw"] // CONFIG["charger_kw"])


@dataclass(frozen=True)
class Session:
    car_id: str
    arrival: datetime  # UTC
    departure: datetime  # UTC
    slots_needed: int


def random_time(rng: Random, day: date, bounds: list[str]) -> datetime:
    first, last = (to_utc(day, bound) for bound in bounds)
    return first + timedelta(minutes=rng.randint(0, int((last - first).total_seconds() // 60)))


def simulate(night: date) -> list[Session]:
    rng = Random(f"{CONFIG['seed']}/{night}")
    sessions = []
    for number in range(1, CONFIG["cars"] + 1):
        arrival = random_time(rng, night, CONFIG["arrival"])
        departure = random_time(rng, night + timedelta(days=1), CONFIG["departure"])
        need = rng.uniform(*CONFIG["need_kwh"])
        # A car charges by whole quarter-hours, so its need is rounded up
        sessions.append(Session(f"CAR-{number:03d}", arrival, departure, math.ceil(need / KWH_PER_SLOT)))
    return sessions


def save(connection, night: date) -> None:
    """Replace the night: running it twice gives the same rows."""
    lookback = timedelta(days=CONFIG["lookback_days"])
    slots = [(night, slot, to_paris(slot).date(), f"{to_paris(slot):%H:%M}", to_paris(slot).date() - lookback, cutoff(night))
             for slot in night_slots(night)]
    sessions = [(night, s.car_id, s.arrival, s.departure, s.slots_needed, s.slots_needed * KWH_PER_SLOT)
                for s in simulate(night)]
    with connection.cursor() as cursor:
        cursor.execute("DELETE FROM planning.night_slots WHERE night = %s", (night,))
        cursor.execute("DELETE FROM planning.sessions WHERE night = %s", (night,))
        execute_values(cursor, "INSERT INTO planning.night_slots VALUES %s", slots)
        execute_values(cursor, "INSERT INTO planning.sessions VALUES %s", sessions)
