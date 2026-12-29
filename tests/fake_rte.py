"""Rows that look like those of RTE, and a small server that answers like its API, or breaks on demand."""

import json
import re
import threading
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from common.clock import QUARTER, to_paris

REAL_TIME, CORRECTED = "eco2mix-national-tr", "eco2mix-national-cons-def"
RT, CONS, FINAL = "Données temps réel", "Données consolidées", "Données définitives"


def usual_co2(moment: datetime) -> int:
    """Low at night, high in the evening, in Paris time."""
    hour = to_paris(moment).hour
    return 20 if hour < 6 else 60 if 18 <= hour < 23 else 40


def row(moment: datetime, nature: str, co2: int | None, rte_time: str | None = None) -> dict:
    local = to_paris(moment)
    return {"date_heure": f"{moment:%Y-%m-%dT%H:%M:%S}+00:00", "date": f"{local:%Y-%m-%d}",
            "heure": rte_time or f"{local:%H:%M}", "nature": nature, "taux_co2": co2, "consommation": 50000}


def rows(start: datetime, end: datetime, nature: str = RT, co2=usual_co2) -> list[dict]:
    """Corrected figures have a CO2 value only every 30 minutes, like the real ones."""
    result = []
    while start < end:
        empty = nature != RT and start.minute % 30
        result.append(row(start, nature, None if empty else co2(start)))
        start += QUARTER
    return result


class FakeApi:
    def __init__(self, data: dict[str, list[dict]]):
        self.data = data
        self.failures = []  # HTTP codes to return first, then normal answers
        self.down = False
        self.calls = 0
        api = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                api.calls += 1
                code = 503 if api.down else api.failures.pop(0) if api.failures else 200
                body = json.dumps(api.answer(self.path) if code == 200 else {"message": "broken"}).encode()
                self.send_response(code)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def answer(self, path: str) -> dict:
        url = urlparse(path)
        query = {name: values[0] for name, values in parse_qs(url.query).items()}
        data = self.data[url.path.split("/")[1]]
        if "group_by" in query:
            natures = {r["nature"] for r in data}
            return {"results": [{"nature": n, "last": max(r["date_heure"] for r in data if r["nature"] == n)} for n in natures]}
        first, last = re.findall(r"date'([^']+)Z'", query["where"])
        found = sorted((r for r in data if first <= r["date_heure"][:19] < last), key=lambda r: (r["date_heure"], r["heure"]))
        offset = int(query["offset"])
        return {"total_count": len(found), "results": found[offset:offset + int(query["limit"])]}


def day(text: str) -> datetime:
    return datetime.fromisoformat(text)


def hours(count: float) -> timedelta:
    return timedelta(hours=count)
