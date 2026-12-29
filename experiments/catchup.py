"""python -m experiments.catchup    three days without API, then one normal run. Uses the real API.

Works on a temporary copy of the raw files: the real ones are not touched.
"""

import json
import os
import shutil
import tempfile
import time
from datetime import timedelta
from pathlib import Path

from common.clock import utc_now
from common.settings import LAKE, REPORTS
from ingestion import api, lake
from ingestion.catchup import ingest

DAYS = 3


def main() -> dict:
    now = utc_now()
    lost = [now.date() - timedelta(days=age) for age in range(1, DAYS + 1)]
    with tempfile.TemporaryDirectory() as temporary:
        copy = Path(temporary) / "eco2mix"
        shutil.copytree(LAKE, copy)
        for age in range(DAYS + 1):  # as if the program had stopped before these days
            shutil.rmtree(lake.day_folder(copy, api.REAL_TIME, now.date() - timedelta(days=age)), ignore_errors=True)
        missing = [day for day in lost if lake.latest(copy, api.REAL_TIME, day) is None]

        os.environ["ECO2MIX_URL"] = "http://127.0.0.1:9"  # nobody answers there
        try:
            ingest(copy, now)
            error = None
        except api.ApiError as failure:
            error = str(failure)
        del os.environ["ECO2MIX_URL"]

        started = time.perf_counter()
        ingest(copy, now)
        duration = time.perf_counter() - started
        rows = {str(day): lake.read(lake.latest(copy, api.REAL_TIME, day)) for day in lost}
        expected = {str(day): lake.read(lake.latest(LAKE, api.REAL_TIME, day)) for day in lost}
    return {
        "days_missing_during_the_failure": len(missing), "error": error, "catch_up_s": round(duration, 1),
        "rows_per_day": {day: len(values) for day, values in rows.items()},
        "duplicates": sum(len(v) - len({r["date_heure"] for r in v}) for v in rows.values()),
        "same_as_without_failure": rows == expected,
    }


if __name__ == "__main__":
    report = main()
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "catchup.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
