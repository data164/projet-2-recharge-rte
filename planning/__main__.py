"""python -m planning publish [YYYY-MM-DD]    publish tonight's plan, or replay a past night
python -m planning review                   compute the best plan possible, once the real CO2 is known"""

import sys
from datetime import date

from common.clock import to_paris, utc_now
from common.settings import warehouse
from planning.run import Blocked, publish, review

command = sys.argv[1] if len(sys.argv) > 1 else ""
if command == "publish":
    today = to_paris(utc_now()).date()
    night = date.fromisoformat(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2] else today
    try:
        with warehouse() as connection:
            print(publish(connection, night, "live" if night == today else "replay", utc_now()))
    except Blocked as error:
        sys.exit(f"Blocked: {error}")
elif command == "review":
    with warehouse() as connection:
        compared, incomplete, computed = review(connection)
    print(f"{len(compared)} nights compared ({computed} computed now), {len(incomplete)} waiting for the real CO2")
else:
    sys.exit(__doc__)
