from datetime import date, datetime
from itertools import combinations

import pytest

from common.clock import QUARTER, night_slots
from fleet.simulator import CARS_AT_ONCE, Session, simulate
from planning.best import best
from planning.run import periods
from planning.scheduler import cheapest, immediate, usable
from tests.fake_rte import usual_co2

NIGHT = date(2026, 12, 1)
START = datetime(2026, 12, 1, 17)


def total(schedule, co2):
    return sum(co2[slot] for slots in schedule.values() for slot in slots)


@pytest.mark.parametrize("night", [NIGHT, date(2026, 3, 28), date(2026, 10, 24)])
def test_the_three_cases_follow_the_same_rules(night):
    sessions, slots = simulate(night), night_slots(night)
    co2 = {slot: usual_co2(slot) for slot in slots}
    for schedule in (immediate(sessions, slots, CARS_AT_ONCE), cheapest(sessions, slots, co2, CARS_AT_ONCE),
                     best(sessions, slots, co2, CARS_AT_ONCE)):
        for session in sessions:
            chosen = schedule[session.car_id]
            assert len(chosen) == len(set(chosen)) == session.slots_needed
            assert set(chosen) <= set(usable(session, slots))
        everything = [slot for chosen in schedule.values() for slot in chosen]
        assert max(everything.count(slot) for slot in slots) <= CARS_AT_ONCE


def test_the_fleet_is_reproducible_and_changes_every_night():
    assert simulate(NIGHT) == simulate(NIGHT)
    assert simulate(NIGHT) != simulate(date(2026, 12, 2))
    assert len(simulate(NIGHT)) == 200


def test_immediate_is_first_come_first_served():
    slots = [START + n * QUARTER for n in range(4)]
    cars = [Session("late", slots[1], slots[3] + QUARTER, 1), Session("early", slots[0], slots[3] + QUARTER, 2)]
    assert immediate(cars, slots, 1) == {"early": slots[:2], "late": [slots[2]]}


def test_best_moves_a_car_when_the_simple_rule_cannot():
    """Compared with every possible plan, on a case small enough to try them all."""
    slots = [START + n * QUARTER for n in range(4)]
    end = slots[3] + QUARTER
    co2 = dict(zip(slots, (30, 10, 20, 50)))
    cars = [Session("a", slots[0], slots[1] + QUARTER, 1), Session("b", slots[1], end, 2), Session("c", slots[0], end, 1)]
    totals = []
    for a in combinations(usable(cars[0], slots), 1):
        for b in combinations(usable(cars[1], slots), 2):
            for c in combinations(usable(cars[2], slots), 1):
                if len({*a, *b, *c}) == 4:  # one car at a time
                    totals.append(total({"a": a, "b": b, "c": c}, co2))
    assert total(best(cars, slots, co2, 1), co2) == min(totals)
    # Cars with room for two: the simple rule may do as well, never better
    assert total(best(cars, slots, co2, 2), co2) <= total(cheapest(cars, slots, co2, 2), co2)


def test_periods_are_written_in_paris_time():
    assert periods([datetime(2026, 12, 2, 1), datetime(2026, 12, 2, 1, 15), datetime(2026, 12, 2, 4)]) == "02:00-02:30 05:00-05:15"
