"""python -m cloud status            plan of the account, files and queries of this project
python -m cloud publish --yes     send the data to S3, build the dbt models on Athena, compare with PostgreSQL
python -m cloud delete --yes      delete the folder and the database of this project, nothing else

By hand only, to save the credits. Airflow never calls AWS.
"""

import json
import sys
import time
from datetime import datetime, timedelta, timezone

from cloud import aws as cloud
from cloud.export import RESULTS, SOURCES, create_table, differences, export
from common.dbt import dbt
from common.settings import LAKE, PROJECT, REPORTS, warehouse

LOCAL = PROJECT / "data" / "cloud"


def publish(aws: cloud.Aws) -> dict:
    started, began = time.perf_counter(), datetime.now(timezone.utc) - timedelta(seconds=5)
    with warehouse() as connection:
        expected = export(connection, LOCAL)
    files = {f"raw/{path.relative_to(LAKE).as_posix()}": path for path in sorted(LAKE.rglob("*.json.gz"))}
    files |= {f"loaded/{table}/part.json.gz": LOCAL / table / "part.json.gz" for table in SOURCES}
    size = sum(path.stat().st_size for path in files.values())
    sent = cloud.upload(aws, files, cloud.list_objects(aws))
    print(f"S3: {len(files)} files, {size / 1e6:.2f} MB, {sent} sent, {time.perf_counter() - started:.0f} s")

    cloud.run_sql(aws, f"CREATE DATABASE IF NOT EXISTS {cloud.DATABASE}")
    for table in SOURCES:
        cloud.run_sql(aws, f"DROP TABLE IF EXISTS {cloud.DATABASE}.{table}")  # only the description, not the file
        cloud.run_sql(aws, create_table(cloud.DATABASE, table, f"s3://{aws.bucket}/{cloud.PREFIX}loaded/{table}/"))
    dbt("build", "--target", "athena")
    print(f"dbt: models and tests passed on Athena, {time.perf_counter() - started:.0f} s")

    report = {"files": len(files), "files_sent": sent, "sent_mb": round(size / 1e6, 2), "tables": {}}
    for table, keys in RESULTS.items():
        header, rows = expected[table]
        found = cloud.run_sql(aws, f"SELECT {', '.join(header)} FROM {cloud.DATABASE}.{table} ORDER BY {', '.join(keys)}")
        wrong = differences(header, rows, found)
        report["tables"][table] = {"rows": len(rows), "values": len(rows) * len(header), "differences": len(wrong)}
        print(f"{'SAME     ' if not wrong else 'DIFFERENT'} {table:<18} {len(rows):>6} rows, {len(rows) * len(header):>7} values, {len(wrong)} differences")
        for line in wrong[:5]:
            print("   ", line)
    report["athena"] = cloud.usage(aws, began)
    report["put_usd"] = round(sent * cloud.USD_PER_PUT, 5)
    report["duration_s"] = round(time.perf_counter() - started)
    return report


def main() -> None:
    command, confirmed = (sys.argv[1] if len(sys.argv) > 1 else ""), "--yes" in sys.argv
    if command not in ("status", "publish", "delete"):
        sys.exit(__doc__)
    if command != "status" and not confirmed:
        sys.exit(f"'{command}' changes the AWS account: add --yes to confirm")
    aws = cloud.connect()
    if command == "publish":
        report = publish(aws)
        REPORTS.mkdir(parents=True, exist_ok=True)
        (REPORTS / "athena.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report, indent=2))
        if any(table["differences"] for table in report["tables"].values()):
            sys.exit("Athena and PostgreSQL do not agree")
    elif command == "delete":
        print(f"{cloud.delete_everything(aws)} files and database {cloud.DATABASE} deleted")
    else:
        objects = cloud.list_objects(aws)
        print(f"{len(objects)} files, {sum(size for _, size in objects.values()) / 1e6:.2f} MB in {cloud.PREFIX}")
        print(json.dumps(cloud.usage(aws, datetime(2026, 12, 29, tzinfo=timezone.utc)), indent=2))


if __name__ == "__main__":
    main()
