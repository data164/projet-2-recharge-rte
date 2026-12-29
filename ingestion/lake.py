"""Raw files: exactly what the API gave, one folder per dataset and per UTC day.

    data/lake/raw/eco2mix/dataset=eco2mix-national-tr/utc_date=2026-12-28/20261229T160500Z.json.gz

A file never changes. When RTE corrects a day, a new file is added next to the old one. When nothing has
changed, nothing is written: running the same day twice creates no duplicate.
"""

import gzip
import json
import os
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path


def day_folder(lake: Path, dataset: str, day: date) -> Path:
    return lake / f"dataset={dataset}" / f"utc_date={day}"


def encode(rows: list[dict]) -> bytes:
    lines = "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows)
    return gzip.compress(lines.encode("utf-8"), mtime=0)  # mtime=0: same rows, same bytes


def read(path: Path) -> list[dict]:
    with gzip.open(path, "rt", encoding="utf-8") as file:
        return [json.loads(line) for line in file]


def latest(lake: Path, dataset: str, day: date) -> Path | None:
    return max(day_folder(lake, dataset, day).glob("*.json.gz"), default=None)


def utc(row: dict) -> datetime:
    return datetime.fromisoformat(row["date_heure"]).replace(tzinfo=None)


def write(lake: Path, dataset: str, rows: list[dict], fetched_at: datetime) -> list[Path]:
    """Write the days that are new or corrected. Returns the new files."""
    by_day = defaultdict(list)
    for row in rows:
        by_day[utc(row).date()].append(row)
    written = []
    for day, day_rows in sorted(by_day.items()):
        previous = latest(lake, dataset, day)
        if previous and read(previous) == day_rows:
            continue
        path = day_folder(lake, dataset, day) / f"{fetched_at:%Y%m%dT%H%M%SZ}.json.gz"
        path.parent.mkdir(parents=True, exist_ok=True)
        # Written under another name first: a crash cannot leave half a file
        temporary = path.with_suffix(".tmp")
        temporary.write_bytes(encode(day_rows))
        os.replace(temporary, path)
        written.append(path)
    return written


def days(lake: Path, dataset: str) -> list[date]:
    return sorted(date.fromisoformat(folder.name.removeprefix("utc_date="))
                  for folder in (lake / f"dataset={dataset}").glob("utc_date=*") if any(folder.glob("*.json.gz")))
