"""python -m experiments.replay LAST_NIGHT [NIGHTS]

Publish the plan of past nights, as if each evening were today, then compare with reality.
Every night of the period is kept in the result, the bad ones too.
"""

import contextlib
import io
import json
import sys
import time
from datetime import date, timedelta

from common.dbt import dbt
from common.settings import CONFIG, REPORTS, warehouse
from fleet.simulator import save
from planning.run import Blocked, nights_between, publish, review
from warehouse.schema import create_schema


def replay(first: date, last: date) -> dict:
    nights = nights_between(first, last)
    started = time.perf_counter()
    with warehouse() as connection:
        create_schema(connection)
        for night in nights:
            save(connection, night)
    dbt("build", "--select", "+co2_forecast", "--indirect-selection", "cautious")

    blocked = []
    for night in nights:
        try:
            with warehouse() as connection, contextlib.redirect_stdout(io.StringIO()):
                publish(connection, night, "replay")
        except Blocked as error:
            blocked.append(str(error))
    with warehouse() as connection:
        review(connection)
    dbt("build")

    with warehouse() as connection, connection.cursor() as cursor:
        cursor.execute("""SELECT night::text, energy_kwh::float, immediate_kg::float, planned_kg::float, perfect_kg::float,
                                 saved_percent::float, best_saving_percent::float, is_worse, cars_ready::int
                          FROM marts.daily_savings WHERE night BETWEEN %s AND %s ORDER BY night""", (first, last))
        names = [column.name for column in cursor.description]
        rows = [dict(zip(names, row)) for row in cursor.fetchall()]
    total = {case: sum(row[f"{case}_kg"] for row in rows) for case in ("immediate", "planned", "perfect")}
    return {
        "first": str(first), "last": str(last), "nights": len(nights), "compared": len(rows), "blocked": blocked,
        "worse_nights": sum(row["is_worse"] for row in rows),
        "lost_kg_on_worse_nights": sum(row["planned_kg"] - row["immediate_kg"] for row in rows if row["is_worse"]),
        "energy_kwh": sum(row["energy_kwh"] for row in rows),
        "cars_ready": sum(row["cars_ready"] for row in rows), "cars": CONFIG["cars"] * len(rows),
        **{f"{case}_kg": kg for case, kg in total.items()},
        "saved_kg": total["immediate"] - total["planned"],
        "saved_percent": 100 * (1 - total["planned"] / total["immediate"]) if rows else None,
        "best_saving_kg": total["immediate"] - total["perfect"],
        "best_saving_percent": 100 * (1 - total["perfect"] / total["immediate"]) if rows else None,
        "duration_s": time.perf_counter() - started,
        "detail": rows,
    }


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    last_night = date.fromisoformat(sys.argv[1])
    count = int(sys.argv[2]) if len(sys.argv) > 2 else 30
    report = replay(last_night - timedelta(days=count - 1), last_night)
    REPORTS.mkdir(parents=True, exist_ok=True)
    path = REPORTS / f"replay_{report['first']}_{report['last']}.json"
    path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key != "detail"}, indent=2))
    for row in report["detail"]:
        print(f"{row['night']}  immediate {row['immediate_kg']:6.1f}  planned {row['planned_kg']:6.1f}  "
              f"perfect {row['perfect_kg']:6.1f} kg  {row['saved_percent']:+6.1f} %{'  WORSE' if row['is_worse'] else ''}")
