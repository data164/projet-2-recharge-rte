"""Every rule about time is here.

Times are stored in UTC, without exception. Paris time is used only for habits: when people come back,
when they leave, and "the same time yesterday". A night lasts 14 hours, but 13 or 15 when the clocks change.
"""

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from common.settings import CONFIG

PARIS = ZoneInfo("Europe/Paris")
QUARTER = timedelta(minutes=15)


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def to_utc(day: date, wall_time: str) -> datetime:
    """Paris date and time -> UTC, without time zone, as stored in the warehouse."""
    local = datetime.combine(day, time.fromisoformat(wall_time), PARIS)
    return local.astimezone(timezone.utc).replace(tzinfo=None)


def to_paris(moment_utc: datetime) -> datetime:
    return moment_utc.replace(tzinfo=timezone.utc).astimezone(PARIS)


def night_slots(night: date) -> list[datetime]:
    """The quarter-hours of a night, in UTC. `night` is the date of the evening."""
    slot = to_utc(night, CONFIG["night_start"])
    end = to_utc(night + timedelta(days=1), CONFIG["night_end"])
    slots = []
    while slot < end:
        slots.append(slot)
        slot += QUARTER
    return slots


def cutoff(night: date) -> datetime:
    """The plan is published at this time: nothing measured later may be used."""
    return to_utc(night, CONFIG["publish_at"])
