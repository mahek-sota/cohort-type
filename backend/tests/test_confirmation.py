"""The HbA1c confirmation judgment: two qualifying results on different calendar dates."""

from datetime import date
from typing import Any

import duckdb
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from conftest import tiny_db
from phenoctx.api import app
from phenoctx.cohort import HBA1C_LOINC, PRESETS, Judgments, build_cohort, patient_evidence

LABS = {"evidence": "labs", "hba1c_threshold": 6.5}
CONFIRMED = {**LABS, "hba1c_confirmation": "two_dates"}


def cohort_set(con: duckdb.DuckDBPyConnection, **judgments: Any) -> set[str]:
    return set(build_cohort(con, Judgments(**judgments)).evidence_by_patient)


def confirmed_by_hand(
    con: duckdb.DuckDBPyConnection, threshold: float, window: int | None
) -> set[str]:
    """The rule restated in Python over raw rows, independent of the SQL under test."""
    days: dict[str, set[date]] = {}
    for patient, ts, value in con.execute(
        "SELECT PATIENT, DATE, VALUE FROM observations WHERE CODE = ?", [HBA1C_LOINC]
    ).fetchall():
        try:
            qualifies = float(value) >= threshold
        except (TypeError, ValueError):
            qualifies = False
        if qualifies:
            days.setdefault(patient, set()).add(ts.date())
    result = set()
    for patient, found in days.items():
        ordered = sorted(found)
        gaps = [(b - a).days for a, b in zip(ordered, ordered[1:], strict=False)]
        if gaps and (window is None or min(gaps) <= window):
            result.add(patient)
    return result


# --- Confirmation off changes nothing ---


def test_presets_do_not_set_confirmation() -> None:
    for preset in PRESETS.values():
        dumped = preset.judgments.model_dump(exclude_none=True)
        assert "hba1c_confirmation" not in dumped
        assert "confirmation_window_days" not in dumped


@pytest.mark.parametrize(
    ("preset_id", "expected"),
    [
        ("exact-code", 74),
        ("type-2-text", 115),
        ("diabet-text", 474),
        ("hba1c", 41),
        ("text-or-hba1c", 142),
    ],
)
def test_explicit_off_matches_every_preset(
    con: duckdb.DuckDBPyConnection, preset_id: str, expected: int
) -> None:
    payload = {**PRESETS[preset_id].judgments.model_dump(), "hba1c_confirmation": None}
    assert build_cohort(con, Judgments.model_validate(payload)).count == expected


# --- Confirmation on, real data: matches article_assets/confirmation_check.md ---


def test_confirmation_keeps_35_of_the_41(con: duckdb.DuckDBPyConnection) -> None:
    confirmed = cohort_set(con, **CONFIRMED)

    assert len(confirmed) == 35
    assert confirmed <= cohort_set(con, **LABS)


@pytest.mark.parametrize("window", [None, 21, 90, 365, 371, 1099])
@pytest.mark.parametrize("threshold", [6.5, 5.7, 8.0])
def test_sql_matches_the_rule_restated_in_python(
    con: duckdb.DuckDBPyConnection, threshold: float, window: int | None
) -> None:
    judgments = {
        "evidence": "labs",
        "hba1c_threshold": threshold,
        "hba1c_confirmation": "two_dates",
        "confirmation_window_days": window,
    }
    assert cohort_set(con, **judgments) == confirmed_by_hand(con, threshold, window)


def test_confirmed_evidence_shows_two_qualifying_dates(con: duckdb.DuckDBPyConnection) -> None:
    cohort = build_cohort(con, Judgments(**CONFIRMED))

    for rows in cohort.evidence_by_patient.values():
        assert all(float(row.value) >= 6.5 for row in rows)
        assert len({row.date for row in rows}) >= 2


def test_patient_evidence_matches_the_confirmed_cohort(con: duckdb.DuckDBPyConnection) -> None:
    judgments = Judgments(**CONFIRMED)
    cohort = build_cohort(con, judgments)
    dropped = sorted(cohort_set(con, **LABS) - set(cohort.evidence_by_patient))

    for patient_id, rows in cohort.evidence_by_patient.items():
        assert patient_evidence(con, judgments, patient_id) == rows
    assert len(dropped) == 6
    assert patient_evidence(con, judgments, dropped[0]) == []


def test_codes_still_qualify_on_their_own_under_both(con: duckdb.DuckDBPyConnection) -> None:
    codes = cohort_set(con, evidence="codes", include_complications=True)
    both = cohort_set(con, **CONFIRMED | {"evidence": "both", "include_complications": True})

    assert both == codes | cohort_set(con, **CONFIRMED)
    assert len(both) == 138


# --- Constructed edge cases ---


def test_two_results_on_the_same_date_are_not_confirmation() -> None:
    con = tiny_db(
        labs=[("same-day", "2020-01-01 08:00", "7.0"), ("same-day", "2020-01-01 20:00", "7.2")]
    )

    assert cohort_set(con, **LABS) == {"same-day"}
    assert cohort_set(con, **CONFIRMED) == set()


def test_a_result_below_threshold_does_not_confirm() -> None:
    con = tiny_db(labs=[("p", "2020-01-01", "7.0"), ("p", "2020-06-01", "6.4")])

    assert cohort_set(con, **CONFIRMED) == set()


def test_threshold_is_inclusive_for_both_results() -> None:
    con = tiny_db(labs=[("p", "2020-01-01", "6.5"), ("p", "2020-06-01", "6.5")])

    assert cohort_set(con, **CONFIRMED) == {"p"}


def test_window_is_inclusive_and_uses_the_closest_pair() -> None:
    con = tiny_db(
        labs=[
            ("p", "2020-01-01 23:00", "7.0"),
            ("p", "2021-01-01 01:00", "7.0"),
            ("p", "2021-04-11 09:00", "7.0"),  # 100 calendar days after the previous result
        ]
    )

    assert cohort_set(con, **CONFIRMED, confirmation_window_days=99) == set()
    assert cohort_set(con, **CONFIRMED, confirmation_window_days=100) == {"p"}


def test_confirmed_evidence_lists_every_qualifying_row() -> None:
    con = tiny_db(
        labs=[("p", "2020-01-01", "7.0"), ("p", "2020-03-01", "6.0"), ("p", "2021-01-01", "6.8")]
    )

    rows = patient_evidence(con, Judgments(**CONFIRMED), "p")

    assert [(row.date, row.value) for row in rows] == [("2020-01-01", "7.0"), ("2021-01-01", "6.8")]


# --- Validation and API ---


@pytest.mark.parametrize(
    "judgments",
    [
        pytest.param(
            {"evidence": "codes", "include_diagnosis": True, "hba1c_confirmation": "two_dates"},
            id="codes-with-confirmation",
        ),
        pytest.param({**LABS, "confirmation_window_days": 90}, id="window-without-confirmation"),
        pytest.param({**CONFIRMED, "confirmation_window_days": 0}, id="window-zero"),
        pytest.param({**CONFIRMED, "confirmation_window_days": 1.5}, id="window-not-whole-days"),
        pytest.param({**LABS, "hba1c_confirmation": "three_dates"}, id="unknown-confirmation"),
    ],
)
def test_invalid_confirmation_is_rejected(judgments: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        Judgments.model_validate(judgments)


def test_api_applies_confirmation() -> None:
    with TestClient(app) as client:
        body = client.post("/cohort", json=CONFIRMED).json()
        patient_id = body["patients"][0]["id"]
        evidence = client.get(f"/patients/{patient_id}/evidence", params=CONFIRMED).json()
        windowed = client.post("/cohort", json={**CONFIRMED, "confirmation_window_days": 90})

    assert body["count"] == 35
    assert len({row["date"] for row in evidence["evidence"]}) >= 2
    assert windowed.json()["count"] == 13
