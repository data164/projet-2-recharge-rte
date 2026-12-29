"""Raw files -> table raw.eco2mix. Each file is loaded once, in one transaction."""

from pathlib import Path

from psycopg2.extras import execute_values

from common.clock import to_paris
from ingestion import lake


def table_row(row: dict, source_file: str) -> tuple:
    moment = lake.utc(row)
    local = to_paris(moment)
    half_hour = moment.replace(minute=moment.minute // 30 * 30)
    return (
        source_file, source_file.split("/")[0].removeprefix("dataset="), row["nature"],
        moment, half_hour, local.date(), f"{local:%H:%M}", row["heure"],
        row["taux_co2"], row["consommation"],
    )


def load(connection, folder: Path) -> int:
    """Returns the number of new files."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT source_file FROM raw.loaded_files")
        known = {name for name, in cursor.fetchall()}
        files = {path.relative_to(folder).as_posix(): path for path in folder.glob("dataset=*/utc_date=*/*.json.gz")}
        new = sorted(files.keys() - known)
        rows = [table_row(row, name) for name in new for row in lake.read(files[name])]
        if new:
            execute_values(cursor, "INSERT INTO raw.eco2mix VALUES %s", rows, page_size=2000)
            execute_values(cursor, "INSERT INTO raw.loaded_files (source_file) VALUES %s", [(name,) for name in new])
    return len(new)
