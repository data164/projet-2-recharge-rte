"""Client of the eCO2mix API (RTE, on the ODRE portal). Free, no account, 50,000 calls a month."""

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime

BASE_URL = "https://odre.opendatasoft.com/api/explore/v2.1/catalog/datasets"
REAL_TIME = "eco2mix-national-tr"
CORRECTED = "eco2mix-national-cons-def"  # consolidated, then final figures
PAGE = 100  # the maximum accepted by the API
MAX_OFFSET = 10_000  # the API refuses to go further
ATTEMPTS = 4
FIRST_WAIT = 2  # seconds, then 4, then 8


class ApiError(RuntimeError):
    pass


def call(dataset: str, **params) -> dict:
    """One call. Tries again when the failure may be temporary, never when the request itself is wrong."""
    base = os.environ.get("ECO2MIX_URL") or BASE_URL
    url = f"{base}/{dataset}/records?{urllib.parse.urlencode(params)}"
    for attempt in range(1, ATTEMPTS + 1):
        try:
            with urllib.request.urlopen(url, timeout=30) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            reason = f"HTTP {error.code}"
            if error.code < 500 and error.code != 429:
                raise ApiError(f"{dataset}: {reason}, {error.read(300).decode(errors='replace')}") from None
        except (OSError, ValueError) as error:  # no network, timeout, or a truncated answer
            reason = str(error)
        if attempt < ATTEMPTS:
            time.sleep(FIRST_WAIT * 2 ** (attempt - 1))
    raise ApiError(f"{dataset}: no valid answer after {ATTEMPTS} attempts ({reason})")


def fetch(dataset: str, start: datetime, end: datetime) -> list[dict]:
    """Every row with start <= date_heure < end (UTC), page after page."""
    where = f"date_heure >= date'{start:%Y-%m-%dT%H:%M:%S}Z' and date_heure < date'{end:%Y-%m-%dT%H:%M:%S}Z'"
    rows = []
    while True:
        # The order must be complete: when the clocks change, two rows can have the same date_heure
        page = call(dataset, where=where, order_by="date_heure,heure", limit=PAGE, offset=len(rows))
        rows += page["results"]
        if len(rows) >= page["total_count"]:
            return rows
        if not page["results"] or len(rows) + PAGE > MAX_OFFSET:
            raise ApiError(f"{dataset}: {len(rows)} rows received out of {page['total_count']}")


def available(dataset: str) -> dict[str, datetime]:
    """Kind of figures (real time, consolidated, final) -> last moment available."""
    page = call(dataset, select="nature,max(date_heure) as last", where="date_heure <= now()", group_by="nature", limit=10)
    return {row["nature"]: datetime.fromisoformat(row["last"]).replace(tzinfo=None) for row in page["results"]}
