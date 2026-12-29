"""The eMERGE code mapping must match the data and its documentation."""

import duckdb
import pytest

from conftest import needs_full_csvs
from phenoctx.cohort import CODE_GROUPS
from phenoctx.db import EXTRACT_DIR, REPO_ROOT, connect
from phenoctx.emerge import (
    CODE_SETS,
    NOT_IN_PERSON_VISITS,
    TYPE_1_SNOMED,
    UNLISTED_MEDICATIONS,
    VISIT_CLASSES,
)

ALL_CODES = [
    (spec["table"], code, text)
    for spec in CODE_SETS.values()
    for code, text in spec["codes"].items()
] + [("medications", code, text) for code, text in UNLISTED_MEDICATIONS.items()]


@pytest.mark.parametrize(("table", "code", "description"), ALL_CODES)
def test_every_mapped_code_exists_with_this_description(
    con: duckdb.DuckDBPyConnection, table: str, code: str, description: str
) -> None:
    found = con.execute(f"SELECT DISTINCT DESCRIPTION FROM {table} WHERE CODE = ?", [code])

    assert found.fetchall() == [(description,)]


def test_no_code_is_in_two_sets() -> None:
    codes = [(table, code) for table, code, _ in ALL_CODES]

    assert len(codes) == len(set(codes))


def test_the_data_has_no_type_1_code(con: duckdb.DuckDBPyConnection) -> None:
    count = con.execute("SELECT count(*) FROM conditions WHERE CODE = ?", [TYPE_1_SNOMED])

    assert count.fetchone() == (0,)


def test_type_2_codes_are_the_apps_coded_cohort() -> None:
    """The 169 coded patients and the algorithm's type 2 patients are the same by construction."""
    groups = ("diagnosis", "complications", "other_complications")
    coded = {code for group in groups for code in CODE_GROUPS[group]}

    assert set(CODE_SETS["type_2_diagnosis"]["codes"]) == coded


def test_the_documentation_lists_every_code() -> None:
    page = (REPO_ROOT / "docs" / "emerge_mapping.md").read_text()
    codes = [code for _, code, _ in ALL_CODES] + [TYPE_1_SNOMED, *NOT_IN_PERSON_VISITS]

    assert [code for code in codes if code not in page] == []
    assert [name for name in VISIT_CLASSES if name not in page] == []


def test_each_patient_has_at_most_two_visit_dates_in_the_extract() -> None:
    con = connect(EXTRACT_DIR)
    most, rows, days = con.execute(
        "SELECT max(n), sum(n), sum(d) FROM (SELECT count(*) AS n, "
        "count(DISTINCT CAST(START AS DATE)) AS d FROM encounters GROUP BY PATIENT)"
    ).fetchone()

    assert (most, rows) == (2, days)


@needs_full_csvs
def test_excluded_visits_exist_in_the_included_classes(con: duckdb.DuckDBPyConnection) -> None:
    rows = con.execute(
        "SELECT DISTINCT CODE, DESCRIPTION FROM encounters "
        "WHERE list_contains(?, CODE) AND list_contains(?, ENCOUNTERCLASS)",
        [list(NOT_IN_PERSON_VISITS), list(VISIT_CLASSES)],
    ).fetchall()

    assert dict(rows) == NOT_IN_PERSON_VISITS
