"""Decide what to ask to the API, by looking at what is missing.

Nobody has to tell the program that it was stopped for three days: it compares the raw files with the
calendar, and asks for the missing days.
"""

from datetime import date, datetime, time, timedelta
from pathlib import Path

from ingestion import api, lake

FIRST_DAY = date(2026, 1, 1)
RECHECK = 3  # RTE still corrects the last days: ask for them again each time
ROWS_PER_DAY = 96
CHUNK = 14  # days per request, to stay far below the limit of 10,000 rows


def midnight(day: date) -> datetime:
    return datetime.combine(day, time())


def groups(days: list[date]) -> list[tuple[date, date]]:
    """Neighbouring days are asked together: [1, 2, 3, 7] -> (1, 3), (7, 7)."""
    result = []
    for day in sorted(days):
        if result and day == result[-1][1] + timedelta(days=1) and (day - result[-1][0]).days < CHUNK:
            result[-1] = (result[-1][0], day)
        else:
            result.append((day, day))
    return result


def real_time_days(folder: Path, after: date, today: date) -> list[date]:
    """From the end of the corrected figures until today: missing or incomplete days, plus the last ones."""
    wanted = []
    day = max(after, FIRST_DAY)
    while day <= today:
        path = lake.latest(folder, api.REAL_TIME, day)
        if (today - day).days < RECHECK or path is None or len(lake.read(path)) < ROWS_PER_DAY:
            wanted.append(day)
        day += timedelta(days=1)
    return wanted


def corrected_days(folder: Path, last_by_nature: dict[str, datetime]) -> list[date]:
    """Days never received, and days that were consolidated and are now final."""
    if not last_by_nature:
        return []
    final_until = max((last for nature, last in last_by_nature.items() if "finiti" in nature), default=datetime.min).date()
    wanted = []
    day = FIRST_DAY
    while day <= max(last_by_nature.values()).date():
        path = lake.latest(folder, api.CORRECTED, day)
        if path is None or (day < final_until and any("finiti" not in row["nature"] for row in lake.read(path))):
            wanted.append(day)
        day += timedelta(days=1)
    return wanted


def ingest(folder: Path, now: datetime) -> dict:
    """Fetch what is missing. If the API stops in the middle, the days already received are kept."""
    report = {"files": 0, "days_requested": 0}
    corrected = api.available(api.CORRECTED)
    end_of_corrected = max(corrected.values(), default=midnight(FIRST_DAY)).date()
    plans = [
        (api.CORRECTED, corrected_days(folder, corrected)),
        (api.REAL_TIME, real_time_days(folder, end_of_corrected, now.date())),
    ]
    for dataset, days in plans:
        report["days_requested"] += len(days)
        for first, last in groups(days):
            end = min(midnight(last + timedelta(days=1)), now)  # the API also gives empty rows for the future
            rows = api.fetch(dataset, midnight(first), end)
            report["files"] += len(lake.write(folder, dataset, rows, now))
    return report
