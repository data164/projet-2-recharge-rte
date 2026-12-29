"""Find the real reason of a failure in the output of a program.

Used by the alerts of Airflow, which only knows that "the command returned a non-zero exit code".
"""

import re

MAX_LENGTH = 500
FAILED_CHECK = re.compile(r"^FAILED (?P<check>.+?)\s{2,}(?P<measured>.+)$")  # written by the quality check
ERROR = re.compile(r"^(?P<error>(?:\w+\.)*\w*(?:Error|Exception)\b: .+|Blocked: .+)$")
DBT_FAILURE = re.compile(r"(?P<error>(?:Failure|Error) in (?:test|model) \S+)")


def failure_reason(output: str) -> str:
    lines = [line.rstrip() for line in output.splitlines()]
    reasons = [f"{match['check']} ({match['measured']})" for line in lines if (match := FAILED_CHECK.match(line))]
    if not reasons:
        reasons = [match["error"] for line in lines if (match := DBT_FAILURE.search(line))]
    if not reasons:
        reasons = [match["error"] for line in lines if (match := ERROR.match(line))][-1:]
    if not reasons:
        reasons = [line.strip() for line in lines if line.strip()][-3:]
    return " | ".join(reasons)[:MAX_LENGTH] or "no message, see the log of the task in Airflow"
