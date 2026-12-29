"""python -m fleet [YYYY-MM-DD]    simulate the cars of a night (tonight by default)"""

import sys
from datetime import date

from common.clock import to_paris, utc_now
from common.settings import warehouse
from fleet.simulator import save
from warehouse.schema import create_schema

night = date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1] else to_paris(utc_now()).date()
with warehouse() as connection:
    create_schema(connection)
    save(connection, night)
print(f"cars of the night of {night} saved")
