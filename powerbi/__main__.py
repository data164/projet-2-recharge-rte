"""python -m powerbi FIRST_NIGHT LAST_NIGHT    write the two files of the Power BI report

Only whole numbers (grams, cars): a French Windows expects a comma and a file has a point, so a decimal
number could be read wrong. The report divides by 1000 to show kilograms.
"""

import csv
import sys
from datetime import date

from common.settings import PROJECT, warehouse

FOLDER = PROJECT / "data" / "powerbi"

NIGHTS = """
SELECT night AS nuit,
       round(immediate_kg * 1000)::int AS immediat_g,
       round(planned_kg * 1000)::int AS planning_g,
       round(perfect_kg * 1000)::int AS ideal_g,
       round(saved_kg * 1000)::int AS evite_g,
       CASE WHEN is_worse THEN round(-saved_kg * 1000)::int ELSE 0 END AS perdu_g,
       is_worse::int AS mauvaise_nuit
FROM marts.daily_savings WHERE night BETWEEN %s AND %s ORDER BY night"""

# One row per quarter-hour. ordre: 1 for 18 h, 14 for 7 h, to sort the hours as a night and not as a day
QUARTERS = """
SELECT slots.night AS nuit, slots.slot_utc AS debut_utc,
       left(slots.local_time, 2) || ' h' AS heure,
       (left(slots.local_time, 2)::int + 6) %% 24 + 1 AS ordre,
       co2.co2_g_per_kwh AS co2_g_par_kwh,
       count(*) FILTER (WHERE scenario = 'immediate') AS voitures_immediat,
       count(*) FILTER (WHERE scenario = 'planned') AS voitures_planning
FROM planning.night_slots AS slots
JOIN marts.daily_savings AS compared ON compared.night = slots.night
JOIN marts.co2_quarter_hour AS co2 ON co2.slot_utc = slots.slot_utc
LEFT JOIN planning.schedule AS schedule ON schedule.night = slots.night AND schedule.slot_utc = slots.slot_utc
WHERE slots.night BETWEEN %s AND %s
GROUP BY slots.night, slots.slot_utc, slots.local_time, co2.co2_g_per_kwh ORDER BY slots.slot_utc"""


def export(first: date, last: date) -> dict[str, list[tuple]]:
    FOLDER.mkdir(parents=True, exist_ok=True)
    tables = {}
    with warehouse() as connection, connection.cursor() as cursor:
        for name, sql in (("nuits", NIGHTS), ("quarts_heure", QUARTERS)):
            cursor.execute(sql, (first, last))
            rows = cursor.fetchall()
            with (FOLDER / f"{name}.csv").open("w", newline="", encoding="utf-8") as file:
                writer = csv.writer(file)
                writer.writerow([column.name for column in cursor.description])
                writer.writerows(rows)
            tables[name] = rows
    return tables


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    nights, quarters = export(*map(date.fromisoformat, sys.argv[1:])).values()
    immediate, planned, ideal, saved, lost, worse = (sum(row[n] for row in nights) for n in range(1, 7))
    print(f"{len(nights)} nights, {len(quarters)} quarter-hours in {FOLDER}")
    print("The report must show:")
    print(f"  CO2 immediat {immediate / 1000:.1f}  planning {planned / 1000:.1f}  ideal {ideal / 1000:.1f} kg")
    print(f"  CO2 evite {saved / 1000:.1f} kg, {100 * saved / immediate:.1f} %   mauvaises nuits {worse}   CO2 perdu {lost / 1000:.1f} kg")
    for hour in ("19 h", "03 h"):
        rows = [row for row in quarters if row[2] == hour]
        print(f"  {hour}: CO2 {sum(r[4] for r in rows) / len(rows):.1f} g/kWh, "
              f"immediat {sum(r[5] for r in rows) / len(rows):.1f} cars, planning {sum(r[6] for r in rows) / len(rows):.1f} cars")
