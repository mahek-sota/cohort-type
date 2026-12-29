"""The published eMERGE algorithm: each case path, each control criterion, and the date rules."""

import itertools
from collections import Counter

import duckdb
import pytest
from fastapi.testclient import TestClient

from conftest import needs_full_csvs, tiny_db
from phenoctx.api import app
from phenoctx.db import DEFAULT_CSV_DIR, EXTRACT_DIR, connect
from phenoctx.emerge import (
    CASE_LAB_CUTOFFS,
    CASE_PATHS,
    CONTROL_CRITERIA,
    CONTROL_LAB_CUTOFFS,
    TYPE_1_SNOMED,
    EmergePatient,
    Facts,
    evaluate_all,
    evaluate_patient,
    failed_controls,
    matching_paths,
)

TYPE_2 = "44054006"
NEUROPATHY = "368581000119106"  # Also a type 2 code
PREDIABETES = "714628002"
METFORMIN = "860975"
INSULIN = "106892"
LIRAGLUTIDE = "897122"
METER = "337414009"
CHECKUP = "162673000"
TELEMEDICINE = "448337001"

# A patient "p" who meets every control criterion. Tests change one thing at a time.
VISITS = [("p", "2020-01-01", "wellness", CHECKUP), ("p", "2021-01-01", "ambulatory", CHECKUP)]
GLUCOSE = [("p", "2020-01-01", "85")]


def run(**events: list) -> EmergePatient:
    return evaluate_patient(tiny_db(patients=["p"], **events), "p")


def run_control(**events: list) -> EmergePatient:
    return run(**{"visits": VISITS, "glucose": GLUCOSE, **events})


def rows(patient: EmergePatient) -> list[tuple[str, int, str]]:
    return [(e.table, e.row, e.date) for e in patient.evidence]


# --- The rules as data ---


def test_case_paths_never_overlap_and_no_case_is_a_control() -> None:
    """Every combination of facts the case rules look at, including the date order."""
    dates = [None, "2020-01-01", "2020-01-02"]
    for type_1, type_2, medication, insulin, labs in itertools.product(
        [0, 1], [0, 1, 2], dates, dates, [0, 1]
    ):
        facts = Facts(
            type_1_codes=type_1,
            type_2_dates=type_2,
            first_type_2_medication=medication,
            first_insulin=insulin,
            case_abnormal_labs=labs,
            visit_dates=2,
            glucose_tests=1,
            control_abnormal_labs=labs,
            control_diagnoses=type_1 + type_2,
            control_treatments=(medication is not None) + (insulin is not None),
        )
        paths = matching_paths(facts)
        assert len(paths) <= 1, facts
        assert not (paths and not failed_controls(facts)), facts
        assert not (paths and type_1), facts


def test_every_control_criterion_names_a_fact() -> None:
    assert [rule["id"] for rule in CONTROL_CRITERIA] == ["C1", "C2", "C3", "C4", "C5", "C6"]
    assert {rule["fact"] for rule in CONTROL_CRITERIA} <= set(Facts.model_fields)


def test_cutoffs_are_the_published_ones() -> None:
    assert CASE_LAB_CUTOFFS == {"random_glucose": 200, "fasting_glucose": 125, "hba1c": 6.5}
    assert CONTROL_LAB_CUTOFFS == {"random_glucose": 110, "fasting_glucose": 110, "hba1c": 6.0}
    text = next(rule["text"] for rule in CONTROL_CRITERIA if rule["id"] == "C3")
    assert "110 mg/dl" in text and "6.0%" in text


# --- Case paths ---

DIAGNOSED = [("p", TYPE_2, "2019-01-01")]
ON_METFORMIN = [("p", METFORMIN, "2020-01-01")]
ON_INSULIN = [("p", INSULIN, "2021-01-01")]
HIGH_HBA1C = [("p", "2020-06-01", "6.5")]
LOW_HBA1C = [("p", "2020-06-01", "6.4")]
TWO_DIAGNOSES = [*DIAGNOSED, ("p", NEUROPATHY, "2020-01-01")]

CASES = {
    "path_1": {"conditions": DIAGNOSED, "medications": ON_METFORMIN + ON_INSULIN},
    "path_2": {"conditions": DIAGNOSED, "medications": ON_METFORMIN},
    "path_3": {"conditions": DIAGNOSED, "labs": HIGH_HBA1C},
    "path_4": {"medications": ON_METFORMIN, "labs": HIGH_HBA1C},
    "path_5": {"conditions": TWO_DIAGNOSES, "medications": ON_INSULIN},
}


@pytest.mark.parametrize("path", CASES)
def test_each_case_path(path: str) -> None:
    patient = run(**CASES[path])

    assert (patient.status, patient.path) == ("case", path)


def test_every_path_is_tested() -> None:
    assert list(CASES) == [path["id"] for path in CASE_PATHS]


@pytest.mark.parametrize("path", CASES)
def test_a_type_1_code_excludes_every_path(path: str) -> None:
    """On any date, here long after everything else."""
    events = CASES[path]
    type_1 = ("p", TYPE_1_SNOMED, "2025-01-01")
    patient = run(**{**events, "conditions": [*events.get("conditions", []), type_1]})

    assert (patient.status, patient.path) == ("neither", None)
    assert ("conditions", "2025-01-01") in [(e.table, e.date) for e in patient.evidence]


@pytest.mark.parametrize(
    "events",
    [
        pytest.param({"conditions": DIAGNOSED}, id="code only"),
        pytest.param({"conditions": DIAGNOSED, "labs": LOW_HBA1C}, id="code, lab below cut-off"),
        pytest.param({"medications": ON_METFORMIN}, id="medication only"),
        pytest.param({"medications": ON_METFORMIN, "labs": LOW_HBA1C}, id="medication, low lab"),
        pytest.param({"labs": [*HIGH_HBA1C, ("p", "2021-06-01", "9.0")]}, id="labs only"),
        pytest.param({"medications": ON_INSULIN, "labs": HIGH_HBA1C}, id="insulin and lab"),
        pytest.param({"conditions": DIAGNOSED, "medications": ON_INSULIN}, id="one code date"),
        pytest.param(
            {"conditions": [("p", PREDIABETES, "2019-01-01")], "labs": HIGH_HBA1C},
            id="prediabetes and lab",
        ),
        pytest.param(
            {"medications": [("p", LIRAGLUTIDE, "2020-01-01")], "labs": HIGH_HBA1C},
            id="unlisted medication and lab",
        ),
    ],
)
def test_not_enough_for_a_case(events: dict) -> None:
    patient = run(**events)

    assert (patient.status, patient.path) == ("neither", None)


@pytest.mark.parametrize(("value", "path"), [("199.9", None), ("200", "path_3")])
def test_case_glucose_cutoff(value: str, path: str | None) -> None:
    assert run(conditions=DIAGNOSED, glucose=[("p", "2020-01-01", value)]).path == path


def test_path_4_does_not_check_insulin() -> None:
    """No order is required either: insulin came first here."""
    medications = [("p", INSULIN, "2019-01-01"), *ON_METFORMIN]

    assert run(medications=medications, labs=HIGH_HBA1C).path == "path_4"


# --- Date rules ---


@pytest.mark.parametrize(
    ("metformin", "insulin", "path"),
    [
        (["2020-01-01"], ["2020-01-02"], "path_1"),
        (["2020-01-02"], ["2020-01-01"], None),
        # The rule compares dates, so an earlier time on the same day isn't before.
        (["2020-01-01 08:00"], ["2020-01-01 20:00"], None),
        (["2020-01-01 23:59"], ["2020-01-02 00:01"], "path_1"),
        # Only each drug's first date counts, whatever order the rows are in.
        (["2022-01-01", "2019-01-01"], ["2021-01-01", "2020-01-01"], "path_1"),
        (["2020-01-01", "2023-01-01"], ["2024-01-01", "2019-01-01"], None),
    ],
)
def test_medication_must_start_before_insulin(
    metformin: list[str], insulin: list[str], path: str | None
) -> None:
    medications = [("p", METFORMIN, d) for d in metformin] + [("p", INSULIN, d) for d in insulin]

    assert run(conditions=DIAGNOSED, medications=medications).path == path


def test_insulin_first_is_not_a_case_whatever_else_is_true() -> None:
    medications = [("p", INSULIN, "2018-01-01"), *ON_METFORMIN]
    patient = run(conditions=TWO_DIAGNOSES, medications=medications, labs=HIGH_HBA1C)

    assert (patient.status, patient.path) == ("neither", None)


def test_path_5_needs_two_dates_not_two_codes() -> None:
    same_day = [("p", TYPE_2, "2019-01-01"), ("p", NEUROPATHY, "2019-01-01")]
    same_code = [("p", TYPE_2, "2019-01-01"), ("p", TYPE_2, "2019-01-02")]

    assert run(conditions=same_day, medications=ON_INSULIN).path is None
    assert run(conditions=same_code, medications=ON_INSULIN).path == "path_5"


def test_there_is_no_time_limit_or_order_between_code_and_lab() -> None:
    late_code = [("p", TYPE_2, "2024-01-01")]

    assert run(conditions=late_code, labs=[("p", "1990-01-01", "7.0")]).path == "path_3"


def test_a_later_normal_result_does_not_undo_a_case() -> None:
    labs = [*HIGH_HBA1C, ("p", "2024-01-01", "5.5")]

    assert run(conditions=DIAGNOSED, labs=labs).path == "path_3"


# --- Control criteria ---


def test_control() -> None:
    patient = run_control(labs=[("p", "2020-01-01", "5.9")])

    assert (patient.status, patient.path, patient.failed_controls) == ("control", None, [])


@pytest.mark.parametrize(
    ("failed", "events"),
    [
        pytest.param("C1", {"visits": []}, id="no visits"),
        pytest.param("C1", {"visits": VISITS[:1]}, id="one visit"),
        pytest.param(
            "C1",
            {
                "visits": [
                    ("p", "2020-01-01 08:00", "wellness", CHECKUP),
                    ("p", "2020-01-01 16:00", "outpatient", CHECKUP),
                ]
            },
            id="two visits on one date",
        ),
        pytest.param(
            "C1",
            {"visits": [*VISITS[:1], ("p", "2021-01-01", "emergency", CHECKUP)]},
            id="emergency visit",
        ),
        pytest.param(
            "C1",
            {"visits": [*VISITS[:1], ("p", "2021-01-01", "ambulatory", TELEMEDICINE)]},
            id="telemedicine",
        ),
        pytest.param("C2", {"glucose": []}, id="no glucose"),
        pytest.param(
            "C2", {"glucose": [], "labs": [("p", "2020-01-01", "5.0")]}, id="HbA1c isn't glucose"
        ),
        pytest.param("C3", {"glucose": [("p", "2020-01-01", "110")]}, id="glucose at cut-off"),
        pytest.param(
            "C3",
            {"glucose": [("p", "2010-01-01", "150"), ("p", "2020-01-01", "80")]},
            id="old high glucose",
        ),
        pytest.param("C3", {"labs": [("p", "2020-01-01", "6.0")]}, id="HbA1c at cut-off"),
        pytest.param("C4", {"conditions": [("p", TYPE_2, "2020-01-01")]}, id="type 2"),
        pytest.param("C4", {"conditions": [("p", TYPE_1_SNOMED, "2020-01-01")]}, id="type 1"),
        pytest.param("C4", {"conditions": [("p", PREDIABETES, "2020-01-01")]}, id="prediabetes"),
        pytest.param("C4", {"conditions": [("p", "80394007", "2020-01-01")]}, id="hyperglycemia"),
        pytest.param("C4", {"conditions": [("p", "237602007", "2020-01-01")]}, id="syndrome X"),
        pytest.param("C5", {"medications": ON_METFORMIN}, id="metformin"),
        pytest.param("C5", {"medications": ON_INSULIN}, id="insulin"),
        pytest.param("C5", {"devices": [("p", METER, "2020-01-01")]}, id="glucose meter"),
    ],
)
def test_each_control_criterion_blocks_on_its_own(failed: str, events: dict) -> None:
    patient = run_control(**events)

    assert (patient.status, patient.failed_controls) == ("neither", [failed])


def test_family_history_would_block_a_control() -> None:
    """The data has none, so this checks the rule directly."""
    met = {"visit_dates": 2, "glucose_tests": 1}

    assert failed_controls(Facts(**met)) == []
    assert failed_controls(Facts(**met, family_history=1)) == ["C6"]


def test_just_below_the_control_cutoffs() -> None:
    patient = run_control(
        glucose=[("p", "2020-01-01", "109.9")], labs=[("p", "2020-01-01", "5.99")]
    )

    assert patient.status == "control"


def test_the_gap_between_control_and_case_cutoffs() -> None:
    """HbA1c 6.0 to 6.4 is too high for a control and too low for a case."""
    patient = run_control(conditions=[], labs=[("p", "2020-01-01", "6.2")])

    assert (patient.status, patient.failed_controls) == ("neither", ["C3"])


# --- Evidence ---


def test_case_evidence_is_what_its_path_used() -> None:
    patient = run(
        conditions=[("p", PREDIABETES, "2015-01-01"), *DIAGNOSED],
        labs=[("p", "2018-01-01", "5.0"), *HIGH_HBA1C],
        visits=VISITS,
    )

    assert rows(patient) == [("conditions", 3, "2019-01-01"), ("observations", 3, "2020-06-01")]
    assert patient.evidence[0].roles == ["type_2_diagnosis"]
    assert patient.evidence[1].roles == ["hba1c", "case_abnormal_lab", "control_abnormal_lab"]
    assert (patient.evidence[1].value, patient.evidence[1].units) == ("6.5", "%")


def test_path_1_evidence_has_both_drugs() -> None:
    assert rows(run(**CASES["path_1"])) == [
        ("conditions", 2, "2019-01-01"),
        ("medications", 2, "2020-01-01"),
        ("medications", 3, "2021-01-01"),
    ]


def test_control_evidence_is_two_visits_and_every_lab() -> None:
    later = ("p", "2022-01-01", "wellness", CHECKUP)
    patient = run_control(visits=[*VISITS, later], labs=[("p", "2020-02-01", "5.5")])

    assert rows(patient) == [
        ("encounters", 2, "2020-01-01"),
        ("observations", 3, "2020-01-01"),
        ("observations", 2, "2020-02-01"),
        ("encounters", 3, "2021-01-01"),
    ]


def test_neither_evidence_is_what_blocked_a_control() -> None:
    patient = run_control(
        conditions=[("p", PREDIABETES, "2015-01-01")], devices=[("p", METER, "2015-01-02")]
    )

    assert patient.failed_controls == ["C4", "C5"]
    assert rows(patient) == [("conditions", 2, "2015-01-01"), ("devices", 2, "2015-01-02")]


def test_a_patient_with_no_rows() -> None:
    patient = run()

    assert (patient.status, patient.failed_controls) == ("neither", ["C1", "C2"])
    assert patient.evidence == []


# --- Real data ---


@pytest.fixture(scope="module")
def results(con: duckdb.DuckDBPyConnection) -> list[EmergePatient]:
    return evaluate_all(con)


def test_every_patient_has_one_result(results: list[EmergePatient]) -> None:
    assert len({p.id for p in results}) == len(results) == 1153
    for patient in results:
        assert (patient.path is not None) == (patient.status == "case")
        assert (patient.failed_controls == []) == (patient.status == "control")
        assert patient.evidence or patient.status == "neither"


def test_real_data_counts(results: list[EmergePatient]) -> None:
    """Checked once against separately written SQL, which agreed on every patient."""
    assert Counter(p.status for p in results) == {"case": 115, "control": 58, "neither": 980}
    assert Counter(p.path for p in results if p.path) == {
        "path_1": 5,
        "path_2": 33,
        "path_3": 19,
        "path_5": 58,
    }


def test_one_patient_matches_the_full_run(
    con: duckdb.DuckDBPyConnection, results: list[EmergePatient]
) -> None:
    for status in ("case", "control", "neither"):
        patient = next(p for p in results if p.status == status)
        assert evaluate_patient(con, patient.id) == patient


@needs_full_csvs
def test_extract_and_full_data_give_the_same_results() -> None:
    assert evaluate_all(connect(EXTRACT_DIR)) == evaluate_all(connect(DEFAULT_CSV_DIR))


# --- API ---


def test_api_emerge() -> None:
    with TestClient(app) as client:
        body = client.get("/emerge").json()
        case = next(p for p in body["patients"] if p["path"] == "path_1")
        detail = client.get(f"/emerge/patients/{case['id']}").json()
        missing = client.get("/emerge/patients/nobody")

    assert body["counts"] == {"case": 115, "control": 58, "neither": 980}
    assert [p["count"] for p in body["paths"]] == [5, 33, 19, 0, 58]
    glucose = next(c for c in body["criteria"] if c["id"] == "C2")
    assert (glucose["failed"], glucose["only"]) == (621, 620)
    assert (detail["status"], detail["path"]) == ("case", "path_1")
    assert len(detail["evidence"]) == case["evidence_rows"]
    assert {row["table"] for row in detail["evidence"]} == {"conditions", "medications"}
    assert missing.status_code == 404
