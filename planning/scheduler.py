"""Give quarter-hours to the cars. The three cases follow the same rules:

- a car charges only between its arrival and its departure, and gets everything it needs;
- the site never goes above its power limit.
"""

from collections import Counter
from datetime import datetime

from common.clock import QUARTER
from fleet.simulator import Session

Schedule = dict[str, list[datetime]]


def usable(session: Session, slots: list[datetime]) -> list[datetime]:
    return [slot for slot in slots if session.arrival <= slot and slot + QUARTER <= session.departure]


def immediate(sessions: list[Session], slots: list[datetime], cars_at_once: int) -> Schedule:
    """What happens today: first come, first served, as soon as the car is plugged in."""
    schedule: Schedule = {session.car_id: [] for session in sessions}
    queue = sorted(sessions, key=lambda session: (session.arrival, session.car_id))
    windows = {session.car_id: set(usable(session, slots)) for session in sessions}
    for slot in slots:
        waiting = [s for s in queue if slot in windows[s.car_id] and len(schedule[s.car_id]) < s.slots_needed]
        for session in waiting[:cars_at_once]:
            schedule[session.car_id].append(slot)
    return schedule


def cheapest(sessions: list[Session], slots: list[datetime], co2: dict[datetime, float], cars_at_once: int) -> Schedule:
    """Each car takes the quarter-hours with the least CO2. The cars with the least choice go first.

    With the forecast, this is our plan. With the real CO2, it is the best plan we could have made.
    """
    schedule: Schedule = {}
    used = Counter()
    for session in sorted(sessions, key=lambda s: (len(usable(s, slots)) - s.slots_needed, s.car_id)):
        free = [slot for slot in usable(session, slots) if used[slot] < cars_at_once]
        chosen = sorted(free, key=lambda slot: (co2[slot], slot))[:session.slots_needed]
        schedule[session.car_id] = sorted(chosen)
        used.update(chosen)
    return schedule
