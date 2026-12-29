"""Every call to AWS is here. Nothing outside PREFIX and DATABASE is ever written or deleted.

The bucket and the workgroup belong to the first project, so they are only used, never changed.
"""

import hashlib
import os
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import boto3

from common.settings import load_env

PREFIX = "project-2-charging/"
DATABASE = "disjonova_charging"
WORKGROUP = "disjonova"
MAX_BYTES_PER_QUERY = 10_000_000
USD_PER_TB_SCANNED = 5.0  # Stockholm, December 2026. At least 10 MB are billed per query
USD_PER_PUT, USD_PER_GB_MONTH = 0.005 / 1000, 0.023


@dataclass
class Aws:
    freetier: object
    s3: object
    athena: object
    bucket: str


def connect() -> Aws:
    """The credentials come from `aws login`: temporary, and never written in this project."""
    load_env()
    bucket = os.environ.get("AWS_BUCKET", "")
    if not bucket.startswith("disjonova-"):
        raise SystemExit("set AWS_BUCKET (disjonova-...) in .env")
    session = boto3.Session(profile_name=os.environ.get("AWS_PROFILE") or None, region_name=os.environ["AWS_REGION"])
    aws = Aws(session.client("freetier", region_name="us-east-1"), session.client("s3"), session.client("athena"), bucket)
    check_free_plan(aws)
    check_workgroup(aws)
    return aws


def check_free_plan(aws: Aws) -> None:
    """Before every other action. Any doubt, including an error of AWS, stops the program."""
    try:
        plan = aws.freetier.get_account_plan_state()
    except Exception as error:
        raise SystemExit(f"cannot check the plan of the account, nothing was done: {error}") from error
    if plan.get("accountPlanType") != "FREE" or plan.get("accountPlanStatus") != "ACTIVE":
        raise SystemExit("the account is not on an active free plan, nothing was done")
    credits = plan.get("accountPlanRemainingCredits", {})
    print(f"free plan active until {plan['accountPlanExpirationDate']:%Y-%m-%d}, {credits.get('amount')} {credits.get('unit')} left")


def check_workgroup(aws: Aws) -> None:
    settings = aws.athena.get_work_group(WorkGroup=WORKGROUP)["WorkGroup"]["Configuration"]
    if not settings["EnforceWorkGroupConfiguration"] or settings.get("BytesScannedCutoffPerQuery") != MAX_BYTES_PER_QUERY:
        raise SystemExit("the limit of 10 MB per query is not active, nothing was done")


def list_objects(aws: Aws) -> dict[str, tuple[str, int]]:
    objects = {}
    for page in aws.s3.get_paginator("list_objects_v2").paginate(Bucket=aws.bucket, Prefix=PREFIX):
        objects.update({item["Key"]: (item["ETag"].strip('"'), item["Size"]) for item in page.get("Contents", [])})
    return objects


def upload(aws: Aws, files: dict[str, Path], existing: dict) -> int:
    """Send what is new or different, eight files at a time. Returns the number of files sent."""

    def send(name: str) -> bool:
        content = files[name].read_bytes()
        if existing.get(PREFIX + name, ("",))[0] == hashlib.md5(content).hexdigest():
            return False
        aws.s3.put_object(Bucket=aws.bucket, Key=PREFIX + name, Body=content)
        return True

    with ThreadPoolExecutor(8) as pool:
        return sum(pool.map(send, files))


def run_sql(aws: Aws, sql: str, timeout: float = 120) -> list[list[str | None]]:
    query = aws.athena.start_query_execution(QueryString=sql, WorkGroup=WORKGROUP)["QueryExecutionId"]
    deadline = time.monotonic() + timeout
    while True:
        execution = aws.athena.get_query_execution(QueryExecutionId=query)["QueryExecution"]
        state = execution["Status"]["State"]
        if state == "SUCCEEDED":
            break
        if state in ("FAILED", "CANCELLED"):
            raise SystemExit(f"Athena: {state}, {execution['Status'].get('StateChangeReason')}\n{sql}")
        if time.monotonic() > deadline:
            aws.athena.stop_query_execution(QueryExecutionId=query)
            raise SystemExit(f"Athena: stopped after {timeout:.0f} s\n{sql}")
        time.sleep(0.5)
    if execution.get("StatementType") != "DML":
        return []
    rows = []
    for page in aws.athena.get_paginator("get_query_results").paginate(QueryExecutionId=query):
        rows += [[cell.get("VarCharValue") for cell in row["Data"]] for row in page["ResultSet"]["Rows"]]
    return rows[1:]  # the first row holds the names of the columns


def usage(aws: Aws, since: datetime) -> dict:
    """What the queries of this project have read, according to Athena itself."""
    ids = []
    for page in aws.athena.get_paginator("list_query_executions").paginate(WorkGroup=WORKGROUP):
        ids += page["QueryExecutionIds"]
        if len(ids) > 2000:
            break
    total = {"queries": 0, "read_bytes": 0, "billed_bytes": 0, "failed": 0, "largest_bytes": 0}
    for start in range(0, len(ids), 50):
        for item in aws.athena.batch_get_query_execution(QueryExecutionIds=ids[start:start + 50])["QueryExecutions"]:
            # The first project never names this database
            ours = DATABASE in item["Query"] or item.get("QueryExecutionContext", {}).get("Database") == DATABASE
            if not ours or item["Status"]["SubmissionDateTime"] < since:
                continue
            read = item.get("Statistics", {}).get("DataScannedInBytes", 0)
            total["queries"] += 1
            total["read_bytes"] += read
            total["largest_bytes"] = max(total["largest_bytes"], read)
            total["failed"] += item["Status"]["State"] != "SUCCEEDED"
            if item.get("StatementType") != "DDL" and item["Status"]["State"] != "FAILED":  # these are free
                total["billed_bytes"] += max(read, MAX_BYTES_PER_QUERY)
    total["usd"] = total["billed_bytes"] / 1e12 * USD_PER_TB_SCANNED
    return total


def delete_everything(aws: Aws) -> int:
    """The database and the folder of this project. Not the bucket, not the workgroup."""
    run_sql(aws, f"DROP DATABASE IF EXISTS {DATABASE} CASCADE")
    keys = list(list_objects(aws))
    assert all(key.startswith(PREFIX) for key in keys)
    for start in range(0, len(keys), 1000):
        batch = [{"Key": key} for key in keys[start:start + 1000]]
        errors = aws.s3.delete_objects(Bucket=aws.bucket, Delete={"Objects": batch, "Quiet": True}).get("Errors")
        if errors:
            raise SystemExit(f"S3 could not delete {len(errors)} files: {errors[0]}")
    return len(keys)
