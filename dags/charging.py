"""Two pipelines, in Paris time.

    charging_plan, 17:05     fetch >> load >> simulate_cars >> forecast >> quality_check >> publish
    charging_review, 09:00   fetch >> load >> real_co2 >> best_plan >> results

If quality_check fails, publish does not run: the cars charge as soon as they are plugged in, as today.
Nothing has to be done after a failure of the API: the next fetch asks for every missing day by itself.
"""

import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG, Param

PROJECT = "/opt/project"
PARIS = ZoneInfo("Europe/Paris")
ALERTS = Path(PROJECT) / "data" / "reports" / "alerts.jsonl"
OUTPUTS = Path("/tmp/charging")  # what each task printed, to put the real reason in the alert
NIGHT = "{{ params.night }}"  # empty: tonight. A past date replays that night
DBT = "$DBT --no-use-colors {command} --project-dir dbt --profiles-dir dbt"
sys.path.insert(0, PROJECT)

from common.failure import failure_reason  # noqa: E402  (needs the line above)


def write_alert(context) -> None:
    """Called when a task has failed for good, after its retries. An e-mail or a chat message could go here."""
    task = context["task_instance"]
    output = OUTPUTS / f"{task.dag_id}.{task.task_id}.txt"
    reason = failure_reason(output.read_text(encoding="utf-8", errors="replace")) if output.exists() else ""
    ALERTS.parent.mkdir(parents=True, exist_ok=True)
    with ALERTS.open("a", encoding="utf-8") as file:
        file.write(json.dumps({
            "at": datetime.now(timezone.utc).isoformat(), "pipeline": task.dag_id, "task": task.task_id,
            "run": context["run_id"], "reason": reason,
        }, ensure_ascii=False) + "\n")


def task(task_id: str, command: str, **options) -> BashOperator:
    # tee keeps a copy of the output. pipefail: the task still fails if the program fails
    output = f"{OUTPUTS}/{{{{ dag.dag_id }}}}.{task_id}.txt"
    return BashOperator(
        task_id=task_id, bash_command=f"mkdir -p {OUTPUTS}; set -o pipefail; {command} 2>&1 | tee {output}",
        cwd=PROJECT, append_env=True, env={"PYTHONPATH": PROJECT}, **options)


def fetch() -> BashOperator:
    # The program already tries four times in a few seconds. These retries are for a longer failure.
    # 17:05 + 4 x 10 minutes: still before 18:00, when the first cars arrive
    minutes = float(os.environ.get("FETCH_RETRY_MINUTES") or 10)
    return task("fetch", "python3 -m ingestion fetch", retries=4, retry_delay=timedelta(minutes=minutes))


COMMON = {
    "start_date": datetime(2026, 12, 29, tzinfo=PARIS),
    "catchup": False,  # a plan published after the night is useless. The missing data are fetched anyway
    "max_active_runs": 1,
    "default_args": {
        # One place for the two pipelines: after a sleep of the PC they start together, and must not load the same file
        "pool": "warehouse",
        "retries": 1, "retry_delay": timedelta(seconds=20), "execution_timeout": timedelta(minutes=15),
        "on_failure_callback": write_alert,
    },
    "tags": ["disjonova"],
}

with DAG("charging_plan", description="Tonight's charging plan", schedule="5 17 * * *",
         params={"night": Param("", type="string", description="Empty for tonight, or a past date (YYYY-MM-DD) to replay")},
         **COMMON):
    (
        fetch()
        >> task("load", "python3 -m ingestion load")
        >> task("simulate_cars", f"python3 -m fleet '{NIGHT}'")
        >> task("forecast", DBT.format(command="build --select +co2_forecast --indirect-selection cautious"))
        # Same data, same result: trying again would only waste time
        >> task("quality_check", f"python3 -m quality '{NIGHT}'", retries=0)
        >> task("publish", f"python3 -m planning publish '{NIGHT}'", retries=0)
    )

with DAG("charging_review", description="CO2 really avoided last night", schedule="0 9 * * *", **COMMON):
    (
        fetch()
        >> task("load", "python3 -m ingestion load")
        >> task("real_co2", DBT.format(command="build --select +co2_quarter_hour --indirect-selection cautious"))
        >> task("best_plan", "python3 -m planning review")
        >> task("results", DBT.format(command="build"))
    )
