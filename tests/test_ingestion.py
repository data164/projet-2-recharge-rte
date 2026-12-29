from datetime import date

import pytest

from ingestion import api, lake
from ingestion.catchup import groups, ingest
from tests.fake_rte import CONS, CORRECTED, FINAL, REAL_TIME, FakeApi, day, hours, row, rows

NOW = day("2026-01-10T12:00")


@pytest.fixture
def server(monkeypatch):
    fake = FakeApi({CORRECTED: rows(day("2026-01-01"), day("2026-01-04"), CONS), REAL_TIME: rows(day("2026-01-04"), NOW)})
    monkeypatch.setenv("ECO2MIX_URL", fake.url)
    monkeypatch.setattr(api.time, "sleep", lambda seconds: None)
    yield fake
    fake.server.shutdown()


def contents(folder):
    """Dataset and day -> last version."""
    return {(dataset, d): lake.read(lake.latest(folder, dataset, d))
            for dataset in (REAL_TIME, CORRECTED) for d in lake.days(folder, dataset)}


def test_all_the_pages_are_read(server):
    received = api.fetch(REAL_TIME, day("2026-01-04"), day("2026-01-08"))
    assert received == server.data[REAL_TIME][:4 * 96]
    assert server.calls == 4  # 384 rows, 100 per page


def test_a_temporary_failure_is_retried(server):
    server.failures = [503, 429, 500]
    assert len(api.fetch(REAL_TIME, day("2026-01-05"), day("2026-01-06"))) == 96
    assert server.calls == 4


def test_a_wrong_request_is_not_retried(server):
    server.failures = [400]
    with pytest.raises(api.ApiError, match="HTTP 400"):
        api.fetch(REAL_TIME, day("2026-01-05"), day("2026-01-06"))
    assert server.calls == 1


def test_running_twice_writes_nothing_new(server, tmp_path):
    assert ingest(tmp_path, NOW)["files"] == 10
    before = contents(tmp_path)
    assert ingest(tmp_path, NOW + hours(1))["files"] == 0
    assert contents(tmp_path) == before


def test_catch_up_after_three_days_without_api(server, tmp_path):
    ingest(tmp_path / "broken", day("2026-01-06T18:00"))
    server.down = True
    for _ in range(3):
        with pytest.raises(api.ApiError, match="4 attempts"):
            ingest(tmp_path / "broken", NOW)
    server.down = False
    ingest(tmp_path / "broken", NOW)
    ingest(tmp_path / "never_broken", NOW)
    assert contents(tmp_path / "broken") == contents(tmp_path / "never_broken")


def test_an_interruption_keeps_the_days_already_received(server, tmp_path, monkeypatch):
    real_fetch = api.fetch

    def stops_at_real_time(dataset, start, end):
        if dataset == REAL_TIME:
            raise api.ApiError("network lost")
        return real_fetch(dataset, start, end)

    monkeypatch.setattr(api, "fetch", stops_at_real_time)
    with pytest.raises(api.ApiError):
        ingest(tmp_path, NOW)
    assert lake.days(tmp_path, CORRECTED) == [date(2026, 1, 1), date(2026, 1, 2), date(2026, 1, 3)]


def test_a_correction_adds_a_version_and_keeps_the_old_one(server, tmp_path):
    ingest(tmp_path, NOW)
    server.data[CORRECTED] = rows(day("2026-01-01"), day("2026-01-04"), FINAL, lambda moment: 99)
    assert ingest(tmp_path, NOW + hours(1))["files"] >= 2
    files = sorted(lake.day_folder(tmp_path, CORRECTED, date(2026, 1, 1)).glob("*.json.gz"))
    assert [lake.read(path)[0]["nature"] for path in files] == [CONS, FINAL]


def test_neighbouring_days_are_asked_together():
    days = [date(2026, 1, 7), *(date(2026, 1, d) for d in (1, 2, 3))]
    assert groups(days) == [(date(2026, 1, 1), date(2026, 1, 3)), (date(2026, 1, 7), date(2026, 1, 7))]


def test_two_rows_at_the_same_utc_time_are_both_kept(tmp_path):
    moment = day("2026-03-29T01:00")
    both = [row(moment, CONS, 14, "02:00"), row(moment, CONS, 15, "03:00")]
    lake.write(tmp_path, CORRECTED, both, NOW)
    assert contents(tmp_path)[CORRECTED, date(2026, 3, 29)] == both
