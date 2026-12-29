"""Copy of PostgreSQL, taken in one transaction: the tables to send, and the results Athena must find."""

import gzip
import json
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

# The columns are written here, so there is no Glue crawler to pay
SOURCES = {
    "eco2mix": ("raw", "source_file string, dataset string, nature string, slot_utc timestamp, half_hour_utc timestamp, "
                       "local_date date, local_time string, rte_time string, co2_g_per_kwh int, consumption_mw int"),
    "night_slots": ("planning", "night date, slot_utc timestamp, local_date date, local_time string, lookback_from date, "
                                "cutoff_utc timestamp"),
    "sessions": ("planning", "night date, car_id string, arrival_utc timestamp, departure_utc timestamp, slots_needed int, "
                             "energy_kwh decimal(6,2)"),
    "published_nights": ("planning", "night date, mode string"),
    "schedule": ("planning", "night date, scenario string, car_id string, slot_utc timestamp, energy_kwh decimal(6,2)"),
}
RESULTS = {  # table -> columns that identify a row
    "co2_quarter_hour": ["slot_utc"], "co2_forecast": ["night", "slot_utc"],
    "night_scenario": ["night", "scenario"], "daily_savings": ["night"],
}


def names(columns: str) -> list[str]:
    return [column.split()[0] for column in columns.replace("(6,2)", "").split(", ")]


def text(value):
    return str(value) if isinstance(value, (date, datetime, Decimal)) else value


def read(cursor, sql: str) -> tuple[list[str], list[tuple]]:
    cursor.execute(sql)
    return [column.name for column in cursor.description], cursor.fetchall()


def export(connection, folder: Path) -> dict[str, tuple[list[str], list[tuple]]]:
    connection.set_session(isolation_level="REPEATABLE READ", readonly=True)
    with connection.cursor() as cursor:
        for table, (schema, columns) in SOURCES.items():
            header, rows = read(cursor, f"SELECT {', '.join(names(columns))} FROM {schema}.{table}")
            lines = "".join(json.dumps({n: text(v) for n, v in zip(header, row)}, ensure_ascii=False) + "\n" for row in rows)
            path = folder / table / "part.json.gz"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(gzip.compress(lines.encode("utf-8"), mtime=0))
        return {table: read(cursor, f"SELECT * FROM marts.{table} ORDER BY {', '.join(keys)}") for table, keys in RESULTS.items()}


def create_table(database: str, table: str, location: str) -> str:
    return (f"CREATE EXTERNAL TABLE {database}.{table} ({SOURCES[table][1]}) "
            f"ROW FORMAT SERDE 'org.openx.data.jsonserde.JsonSerDe' LOCATION '{location}'")


def same(expected, found: str | None) -> bool:
    """Exact comparison, floats included: no tolerance."""
    if expected is None or found is None:
        return expected is None and found is None
    if isinstance(expected, bool):
        return found == str(expected).lower()
    if isinstance(expected, datetime):
        return datetime.fromisoformat(found) == expected
    if isinstance(expected, float):
        return float(found) == expected
    if isinstance(expected, (int, Decimal)):
        return Decimal(found) == expected
    return found == str(expected)


def differences(header: list[str], expected: list[tuple], found: list[list[str | None]]) -> list[str]:
    result = [] if len(expected) == len(found) else [f"{len(expected)} rows in PostgreSQL, {len(found)} in Athena"]
    for left, right in zip(expected, found):
        result += [f"{left[0]} {left[1]} {name}: PostgreSQL {a}, Athena {b}" for name, a, b in zip(header, left, right) if not same(a, b)]
    return result
