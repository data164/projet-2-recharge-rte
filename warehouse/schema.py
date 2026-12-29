"""Tables written by Python. Everything else is built by dbt."""

from common.settings import PROJECT


def create_schema(connection) -> None:
    with connection.cursor() as cursor:
        cursor.execute((PROJECT / "warehouse" / "schema.sql").read_text(encoding="utf-8"))
