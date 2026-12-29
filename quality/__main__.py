"""python -m quality [YYYY-MM-DD]    can tonight's plan be published? Stops with an error if not"""

import sys
from datetime import date

from common.clock import to_paris, utc_now
from common.settings import warehouse
from quality.gate import run_checks

night = date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1] else to_paris(utc_now()).date()
with warehouse() as connection:
    checks = run_checks(connection, night)
for check in checks:
    print(f"{'ok    ' if check.passed else 'FAILED'} {check.name:<60}  {check.measured}")
sys.exit(0 if all(check.passed for check in checks) else 1)
