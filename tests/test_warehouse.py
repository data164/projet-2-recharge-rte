"""The whole chain on a real PostgreSQL, in a temporary database: files, dbt, check, plan, comparison."""

import os
import secrets
from datetime import date, datetime

import psycopg2
import pytest

from common import settings
from common.clock import night_slots
from common.dbt import dbt
from common.settings import warehouse
from fleet.simulator import save
from ingestion import lake
from ingestion.load import load
from planning import run
from planning.run import Blocked, publish, review
from quality.gate import run_checks
from tests.fake_rte import CONS, CORRECTED, FINAL, REAL_TIME, day, row, rows, usual_co2
from warehouse.schema import create_schema

SPRING, AUTUMN, WINTER, HOLE = date(2026, 3, 28), date(2026, 10, 24), date(2026, 12, 15), date(2026, 7, 15)
FIRST, SECOND = datetime(2026, 12, 20), datetime(2026, 12, 21)


def query(sql, *values):
    with warehouse() as connection, connection.cursor() as cursor:
        cursor.execute(sql, values)
        return cursor.fetchall()


def forecast(night):
    return query("SELECT slot_utc, forecast_g_per_kwh, days_used FROM marts.co2_forecast WHERE night = %s ORDER BY 1", night)


@pytest.fixture(scope="module")
def folder(tmp_path_factory):
    settings.load_env()
    base = tmp_path_factory.mktemp("warehouse")
    name = f"test_{secrets.token_hex(4)}"
    admin = psycopg2.connect(host=os.environ.get("WAREHOUSE_HOST", "127.0.0.1"), port=os.environ.get("WAREHOUSE_PORT", "5440"),
                             dbname="postgres", user=os.environ["POSTGRES_USER"], password=os.environ["POSTGRES_PASSWORD"])
    admin.autocommit = True
    admin.cursor().execute(f"CREATE DATABASE {name}")
    patch = pytest.MonkeyPatch()
    patch.setenv("WAREHOUSE_DB", name)
    patch.setenv("DBT_TARGET_PATH", str(base / "target"))
    patch.setenv("DBT_LOG_PATH", str(base / "logs"))
    patch.setattr(run, "PUBLISHED", base / "published")

    spring = rows(day("2026-03-13"), day("2026-03-30"), CONS)
    # What RTE really published on 29/03/2026: the hour that does not exist, with other values
    spring += [row(day(f"2026-03-29T01:{m:02}"), CONS, None if m % 30 else 250, f"02:{m:02}") for m in (0, 15, 30, 45)]
    lake.write(base / "lake", CORRECTED, spring, FIRST)
    lake.write(base / "lake", REAL_TIME, rows(day("2026-10-09"), day("2026-10-26")), FIRST)
    lake.write(base / "lake", REAL_TIME, rows(day("2026-11-30"), day("2026-12-17")), FIRST)
    # July: two whole days are missing
    lake.write(base / "lake", REAL_TIME, rows(day("2026-06-30"), day("2026-07-10")), FIRST)
    lake.write(base / "lake", REAL_TIME, rows(day("2026-07-12"), day("2026-07-17")), FIRST)
    with warehouse() as connection:
        create_schema(connection)
        load(connection, base / "lake")
        for night in (SPRING, AUTUMN, WINTER, HOLE):
            save(connection, night)
    dbt("build")
    yield base
    patch.undo()
    admin.cursor().execute(f"DROP DATABASE {name} WITH (FORCE)")
    admin.close()


def test_loading_twice_adds_nothing(folder):
    before = query("SELECT count(*) FROM raw.eco2mix")
    with warehouse() as connection:
        assert load(connection, folder / "lake") == 0
    assert query("SELECT count(*) FROM raw.eco2mix") == before


def test_the_false_hour_of_march_is_ignored(folder):
    values = query("SELECT local_time, co2_g_per_kwh FROM marts.co2_quarter_hour WHERE slot_utc >= '2026-03-29 01:00' AND slot_utc < '2026-03-29 02:00' ORDER BY slot_utc")
    assert values == [("03:00", 20), ("03:15", 20), ("03:30", 20), ("03:45", 20)]


def test_a_half_hourly_value_is_repeated_once(folder):
    values = query("SELECT co2_g_per_kwh, is_repeated FROM marts.co2_quarter_hour WHERE slot_utc BETWEEN '2026-03-20 17:00' AND '2026-03-20 17:45' ORDER BY slot_utc")
    assert values == [(60, False), (60, True), (60, False), (60, True)]


@pytest.mark.parametrize("night, quarter_hours", [(SPRING, 52), (AUTUMN, 60), (WINTER, 56)])
def test_nights_with_a_clock_change(folder, night, quarter_hours):
    lines = forecast(night)
    assert len(lines) == quarter_hours
    assert all(value == usual_co2(slot) and days == 14 for slot, value, days in lines)
    with warehouse() as connection:
        assert "published for 200 cars" in publish(connection, night, "replay")
    assert (folder / "published" / f"plan_{night}.csv").exists()


def test_missing_days_block_the_publication(folder):
    with pytest.raises(Blocked), warehouse() as connection:
        publish(connection, HOLE, "replay")
    assert query("SELECT * FROM planning.published_nights WHERE night = %s", HOLE) == []
    assert not (folder / "published" / f"plan_{HOLE}.csv").exists()


def test_absurd_and_old_values_block_the_publication(folder):
    with warehouse() as connection:
        connection.cursor().execute("UPDATE marts.co2_quarter_hour SET co2_g_per_kwh = 9999 WHERE slot_utc = '2026-12-10 03:00'")
        connection.cursor().execute("DELETE FROM marts.co2_quarter_hour WHERE slot_utc BETWEEN '2026-12-15 11:00' AND '2026-12-15 16:00'")
        failed = {check.name for check in run_checks(connection, WINTER) if not check.passed}
        connection.rollback()
    assert failed == {"CO2 always between 1 and 300 g/kWh", "last value less than 3 h old"}


def test_a_live_plan_is_published_once_and_on_time(folder):
    with warehouse() as connection:
        with pytest.raises(Blocked, match="too late"):
            publish(connection, WINTER, "live", now=datetime(2026, 12, 15, 17, 0))
        with pytest.raises(Blocked, match="too early"):
            publish(connection, WINTER, "live", now=datetime(2026, 12, 15, 15, 59))
        publish(connection, WINTER, "live", now=datetime(2026, 12, 15, 16, 5))
        assert "nothing changed" in publish(connection, WINTER, "live", now=datetime(2026, 12, 15, 16, 6))
        connection.rollback()


def test_after_the_night_real_figures_and_corrections(folder):
    """The last test, because it changes the figures: what comes after the publication never changes the forecast."""
    with warehouse() as connection:
        for night in (SPRING, AUTUMN, WINTER):
            publish(connection, night, "replay")
        assert review(connection) == ([SPRING, AUTUMN, WINTER], [], 3)
        assert review(connection)[2] == 0  # same CO2: nothing to compute again
    before = forecast(WINTER)

    # RTE corrects the night itself, with final figures, and one quarter-hour of autumn is lost
    slots = night_slots(WINTER)
    lake.write(folder / "lake", CORRECTED, rows(slots[0], slots[-1], FINAL, lambda moment: 77), SECOND)
    lost = datetime(2026, 10, 25, 1, 0)
    kept = [r for r in rows(day("2026-10-25"), day("2026-10-26")) if lake.utc(r) != lost]
    lake.write(folder / "lake", REAL_TIME, kept, SECOND)
    with warehouse() as connection:
        assert load(connection, folder / "lake") == 3
    dbt("run", "--select", "+co2_forecast")
    with warehouse() as connection:
        assert review(connection) == ([SPRING, WINTER], [AUTUMN], 1)
    dbt("build")

    assert forecast(WINTER) == before
    assert query("SELECT DISTINCT nature, co2_g_per_kwh FROM marts.co2_quarter_hour WHERE slot_utc BETWEEN %s AND %s",
                 slots[0], slots[-3]) == [(FINAL, 77)]
    assert [night for night, in query("SELECT night FROM marts.daily_savings ORDER BY 1")] == [SPRING, WINTER]
    saved = dict(query("SELECT night, saved_kg FROM marts.daily_savings"))
    assert saved[SPRING] > 0
    assert abs(saved[WINTER]) < 1  # nearly the same CO2 all night: nothing to gain
    ready = query("SELECT DISTINCT cars, cars_ready FROM marts.night_scenario")
    assert ready == [(200, 200)]
