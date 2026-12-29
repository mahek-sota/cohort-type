from collections.abc import Iterator

import duckdb
import pytest

from phenoctx.db import DEFAULT_CSV_DIR, connect

needs_full_csvs = pytest.mark.skipif(
    not (DEFAULT_CSV_DIR / "patients.csv").is_file(),
    reason="Full Synthea CSVs not present; see data/README.md",
)


@pytest.fixture(scope="session")
def con() -> Iterator[duckdb.DuckDBPyConnection]:
    connection = connect()
    yield connection
    connection.close()


def tiny_db(
    labs: list[tuple[str, str, str]] = (),
    conditions: list[tuple[str, str, str]] = (),
    patients: list[str] = (),
    glucose: list[tuple[str, str, str]] = (),
    medications: list[tuple[str, str, str]] = (),
    visits: list[tuple[str, str, str, str]] = (),
    devices: list[tuple[str, str, str]] = (),
) -> duckdb.DuckDBPyConnection:
    """Build a small database in the app's schema, for cases the real data doesn't contain.

    `labs` holds (patient, timestamp, HbA1c value) and `conditions` holds (patient, code, date).
    `glucose` is like `labs`, `medications` and `devices` hold (patient, code, timestamp), and
    `visits` holds (patient, timestamp, class, code).
    Every patient named anywhere is added to `patients`.
    """
    con = duckdb.connect(":memory:")
    con.execute("CREATE TABLE patients (Id VARCHAR, source_line BIGINT)")
    con.execute(
        "CREATE TABLE conditions (START DATE, PATIENT VARCHAR, CODE VARCHAR, "
        "DESCRIPTION VARCHAR, source_line BIGINT)"
    )
    con.execute(
        "CREATE TABLE observations (DATE TIMESTAMP, PATIENT VARCHAR, CODE VARCHAR, "
        "DESCRIPTION VARCHAR, VALUE VARCHAR, UNITS VARCHAR, source_line BIGINT)"
    )
    for table in ("medications", "devices"):
        con.execute(
            f"CREATE TABLE {table} (START TIMESTAMP, PATIENT VARCHAR, CODE VARCHAR, "
            "DESCRIPTION VARCHAR, source_line BIGINT)"
        )
    con.execute(
        "CREATE TABLE encounters (START TIMESTAMP, PATIENT VARCHAR, ENCOUNTERCLASS VARCHAR, "
        "CODE VARCHAR, DESCRIPTION VARCHAR, source_line BIGINT)"
    )
    for line, (patient, ts, value) in enumerate(labs, start=2):
        con.execute(
            "INSERT INTO observations VALUES (?, ?, '4548-4', 'Hemoglobin A1c', ?, '%', ?)",
            [ts, patient, value, line],
        )
    for line, (patient, ts, value) in enumerate(glucose, start=2 + len(labs)):
        con.execute(
            "INSERT INTO observations VALUES (?, ?, '2339-0', 'Glucose', ?, 'mg/dL', ?)",
            [ts, patient, value, line],
        )
    for table, rows in (("medications", medications), ("devices", devices)):
        for line, (patient, code, ts) in enumerate(rows, start=2):
            con.execute(
                f"INSERT INTO {table} VALUES (?, ?, ?, 'test {table}', ?)",
                [ts, patient, code, line],
            )
    for line, (patient, ts, visit_class, code) in enumerate(visits, start=2):
        con.execute(
            "INSERT INTO encounters VALUES (?, ?, ?, ?, 'test visit', ?)",
            [ts, patient, visit_class, code, line],
        )
    for line, (patient, code, date) in enumerate(conditions, start=2):
        con.execute(
            "INSERT INTO conditions VALUES (?, ?, ?, 'test condition', ?)",
            [date, patient, code, line],
        )
    events = [*labs, *glucose, *conditions, *medications, *visits, *devices]
    named = {*patients, *(row[0] for row in events)}
    for line, patient in enumerate(sorted(named), start=2):
        con.execute("INSERT INTO patients VALUES (?, ?)", [patient, line])
    return con
