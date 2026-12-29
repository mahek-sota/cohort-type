"""Build the committed extract: only the rows the app reads, from the full CSVs.

Run with `make extract`. It keeps a fresh clone runnable, since the full CSVs are too large to
commit. The agents never use it, see `phenoctx.agents.open_read_only`.
"""

from pathlib import Path

import duckdb

from phenoctx.cohort import CODE_GROUPS
from phenoctx.db import DEFAULT_CSV_DIR, EXTRACT_DIR, connect
from phenoctx.emerge import (
    CODE_SETS,
    NOT_IN_PERSON_VISITS,
    TYPE_1_SNOMED,
    UNLISTED_MEDICATIONS,
    VISIT_CLASSES,
    Table,
)


def _codes(table: Table) -> set[str]:
    return {code for spec in CODE_SETS.values() if spec["table"] == table for code in spec["codes"]}


def _sql_list(values: set[str]) -> str:
    return ", ".join(f"'{value}'" for value in sorted(values))


def build_extract(con: duckdb.DuckDBPyConnection, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    conditions = {code for group in CODE_GROUPS.values() for code in group}
    conditions |= _codes("conditions") | {TYPE_1_SNOMED}
    medications = _codes("medications") | set(UNLISTED_MEDICATIONS)
    queries = {
        "patients": "SELECT Id, source_line FROM patients",
        "conditions": (
            "SELECT START, STOP, PATIENT, CODE, DESCRIPTION, source_line "
            f"FROM conditions WHERE CODE IN ({_sql_list(conditions)})"
        ),
        "observations": (
            "SELECT DATE, PATIENT, CODE, DESCRIPTION, VALUE, UNITS, source_line "
            f"FROM observations WHERE CODE IN ({_sql_list(_codes('observations'))})"
        ),
        "medications": (
            "SELECT START, STOP, PATIENT, CODE, DESCRIPTION, REASONCODE, REASONDESCRIPTION, "
            f"source_line FROM medications WHERE CODE IN ({_sql_list(medications)})"
        ),
        "devices": (
            "SELECT START, PATIENT, CODE, DESCRIPTION, source_line "
            f"FROM devices WHERE CODE IN ({_sql_list(_codes('devices'))})"
        ),
        # The rule only asks for visits on two dates, so this keeps the first visit on each of a
        # patient's first two visit dates.
        "encounters": f"""
            SELECT START, PATIENT, ENCOUNTERCLASS, CODE, DESCRIPTION, source_line FROM (
                SELECT *,
                    dense_rank() OVER (PARTITION BY PATIENT ORDER BY CAST(START AS DATE)) AS d,
                    row_number() OVER (
                        PARTITION BY PATIENT, CAST(START AS DATE) ORDER BY START, source_line
                    ) AS n
                FROM encounters
                WHERE ENCOUNTERCLASS IN ({_sql_list(set(VISIT_CLASSES))})
                  AND CODE NOT IN ({_sql_list(set(NOT_IN_PERSON_VISITS))})
            ) WHERE d <= 2 AND n = 1
        """,
    }
    for table, query in queries.items():
        path = out_dir / f"{table}.csv"
        con.execute(f"COPY ({query} ORDER BY source_line) TO '{path}' (HEADER)")


def main() -> None:
    build_extract(connect(DEFAULT_CSV_DIR), EXTRACT_DIR)
    for path in sorted(EXTRACT_DIR.glob("*.csv")):
        print(f"{path.name}: {path.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
