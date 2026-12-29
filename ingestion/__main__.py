"""python -m ingestion fetch    ask the API for what is missing, and write the raw files
python -m ingestion load     load the new raw files into PostgreSQL"""

import sys
import time

from common.clock import utc_now
from common.settings import LAKE, warehouse
from ingestion.catchup import ingest
from ingestion.load import load
from warehouse.schema import create_schema

started = time.perf_counter()
command = sys.argv[1] if len(sys.argv) == 2 else ""
if command == "fetch":
    report = ingest(LAKE, utc_now())
    print(f"{report['days_requested']} days requested, {report['files']} files written, {time.perf_counter() - started:.1f} s")
elif command == "load":
    with warehouse() as connection:
        create_schema(connection)
        print(f"{load(connection, LAKE)} new files loaded, {time.perf_counter() - started:.1f} s")
else:
    sys.exit(__doc__)
