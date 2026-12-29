"""The best plan possible, if the real CO2 had been known in advance. Only used as a reference, the day after.

The simple rule of scheduler.py comes very close, but it is not always the best: a car can take a place that
another one needed more. Here, quarter-hours are filled from the least to the most CO2. When no car can take
one more place, cars already served are moved to make room. This gives the lowest total possible.
"""

from collections import deque

from planning.scheduler import Schedule, usable


def best(sessions, slots, co2, cars_at_once) -> Schedule:
    windows = {s.car_id: set(usable(s, slots)) for s in sessions}
    missing = {s.car_id: s.slots_needed for s in sessions}
    taken = {s.car_id: set() for s in sessions}
    for slot in sorted(slots, key=lambda moment: (co2[moment], moment)):
        for _ in range(cars_at_once):
            if not place(slot, windows, missing, taken):
                break
    return {car: sorted(chosen) for car, chosen in taken.items()}


def place(slot, windows, missing, taken) -> bool:
    """Find a car for this slot, moving other cars if needed."""
    came_from = {slot: None}  # slot -> (previous slot, car that leaves this slot for the previous one)
    queue = deque([slot])
    while queue:
        current = queue.popleft()
        for car, window in windows.items():
            if current not in window or current in taken[car]:
                continue
            if missing[car]:
                missing[car] -= 1
                taken[car].add(current)
                while came_from[current]:
                    previous, moved = came_from[current]
                    taken[moved].remove(current)
                    taken[moved].add(previous)
                    current = previous
                return True
            for other in taken[car]:
                if other not in came_from:
                    came_from[other] = (current, car)
                    queue.append(other)
    return False
