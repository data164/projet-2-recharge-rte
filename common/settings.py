"""Paths, configuration and database access, shared by every module."""

import json
import os
from contextlib import contextmanager
from pathlib import Path

import psycopg2

PROJECT = Path(__file__).resolve().parent.parent
CONFIG = json.loads((PROJECT / "config" / "charging.json").read_text(encoding="utf-8"))
LAKE = PROJECT / "data" / "lake" / "raw" / "eco2mix"
PUBLISHED = PROJECT / "data" / "published"
REPORTS = PROJECT / "data" / "reports"


def load_env() -> None:
    """Read .env on the PC. In a container, Docker Compose has already set the variables."""
    path = PROJECT / ".env"
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.startswith("#"):
                name, value = line.split("=", 1)
                os.environ.setdefault(name.strip(), value.strip())


@contextmanager
def warehouse(database: str | None = None):
    """One connection, one transaction: everything is written, or nothing."""
    load_env()
    connection = psycopg2.connect(
        host=os.environ.get("WAREHOUSE_HOST", "127.0.0.1"),
        port=os.environ.get("WAREHOUSE_PORT", "5440"),
        dbname=database or os.environ.get("WAREHOUSE_DB", "charging"),
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        options="-c timezone=UTC",
    )
    try:
        with connection:
            yield connection
    finally:
        connection.close()
