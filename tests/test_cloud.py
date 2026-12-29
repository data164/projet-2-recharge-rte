from datetime import datetime
from decimal import Decimal
from types import SimpleNamespace

import pytest

from cloud import aws as cloud
from cloud.export import SOURCES, create_table, differences, names, same


class FakeS3:
    def __init__(self, keys):
        self.keys = keys

    def get_paginator(self, _):
        return SimpleNamespace(paginate=lambda Bucket, Prefix: [
            {"Contents": [{"Key": key, "ETag": '"x"', "Size": 1} for key in self.keys if key.startswith(Prefix)]}])

    def delete_objects(self, Bucket, Delete):
        self.keys = [key for key in self.keys if {"Key": key} not in Delete["Objects"]]
        return {}


def test_delete_never_touches_the_first_project(monkeypatch):
    queries = []
    monkeypatch.setattr(cloud, "run_sql", lambda aws, sql: queries.append(sql))
    s3 = FakeS3(["raw/a", "analytics/b", "project-2-charging/raw/c", "project-2-charging/dbt/d"])
    assert cloud.delete_everything(SimpleNamespace(s3=s3, bucket="disjonova-x")) == 2
    assert s3.keys == ["raw/a", "analytics/b"]
    assert queries == ["DROP DATABASE IF EXISTS disjonova_charging CASCADE"]


@pytest.mark.parametrize("plan", [{"accountPlanType": "PAID", "accountPlanStatus": "ACTIVE"},
                                  {"accountPlanType": "FREE", "accountPlanStatus": "EXPIRED"}, {}])
def test_nothing_is_done_without_an_active_free_plan(plan):
    with pytest.raises(SystemExit, match="nothing was done"):
        cloud.check_free_plan(SimpleNamespace(freetier=SimpleNamespace(get_account_plan_state=lambda: plan)))


def test_the_comparison_is_exact():
    assert same(0.1 + 0.2, "0.30000000000000004") and not same(0.1 + 0.2, "0.3")
    assert same(Decimal("12.50"), "12.5") and same(True, "true") and same(None, None) and not same(None, "0")
    assert same(datetime(2026, 12, 1, 17), "2026-12-01 17:00:00.000")
    assert differences(["night", "kg"], [("n1", 1.0), ("n2", 2.0)], [["n1", "1.0"]]) == ["2 rows in PostgreSQL, 1 in Athena"]
    assert len(differences(["night", "kg"], [("n1", 1.0)], [["n1", "1.1"]])) == 1


def test_the_tables_describe_the_exported_columns():
    assert names(SOURCES["sessions"][1])[-1] == "energy_kwh"
    assert "energy_kwh decimal(6,2)" in create_table("db", "sessions", "s3://x/")
