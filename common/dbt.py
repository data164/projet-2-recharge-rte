"""Run dbt from Python, with the same settings on the PC, in the tests and in Airflow."""

import os
import subprocess
import sys
from pathlib import Path

from common.settings import PROJECT, load_env


def dbt(*arguments: str) -> None:
    load_env()
    beside_python = Path(sys.executable).with_name("dbt.exe" if os.name == "nt" else "dbt")
    program = os.environ.get("DBT", str(beside_python))
    folder = str(PROJECT / "dbt")
    result = subprocess.run([program, "--quiet", *arguments, "--project-dir", folder, "--profiles-dir", folder],
                            capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode:
        raise RuntimeError(f"dbt {arguments[0]} failed\n{result.stdout[-3000:]}\n{result.stderr[-1000:]}")
