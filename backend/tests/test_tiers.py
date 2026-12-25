"""Case tiers: confirmed, probable, and not a case, from the rules in CASE_TIERS."""

import itertools

import duckdb
import pytest
from fastapi.testclient import TestClient

from conftest import tiny_db
from phenoctx.api import app
from phenoctx.cohort import CODE_GROUPS, PRESETS, Judgments, build_cohort
from phenoctx.tiers import CASE_TIERS, build_tiers, classify, patient_tier

DIAGNOSIS = "44054006"
COMPLICATION = "368581000119106"  # Neuropathy due to type 2 diabetes
OTHER_COMPLICATION = "127013003"  # Disorder of kidney due to diabetes
PREDIABETES = "714628002"


def tiers_of(con: duckdb.DuckDBPyConnection) -> dict[str, tuple[str, list[str]]]:
    return {p.id: (p.tier, p.rules) for p in build_tiers(con).patients}


# --- The rules as data ---


def test_every_combination_of_facts_lands_in_exactly_one_tier() -> None:
    for has_code, dates in itertools.product([False, True], range(5)):
        matching_tiers = [
            spec["tier"]
            for spec in CASE_TIERS["tiers"]
            if any(
                (r["has_code"] is None or r["has_code"] == has_code)
                and dates >= r["min_dates"]
                and (r["max_dates"] is None or dates <= r["max_dates"])
                for r in spec["rules"]
            )
        ]
        assert len(matching_tiers) == 1, (has_code, dates, matching_tiers)


@pytest.mark.parametrize(
    ("has_code", "dates", "tier", "rules"),
    [
        (False, 0, "not_a_case", ["no_evidence"]),
        (False, 1, "probable", ["one_lab_date_only"]),
        (False, 2, "confirmed", ["two_lab_dates"]),
        (True, 0, "probable", ["code_only"]),
        (True, 1, "confirmed", ["code_and_lab"]),
        (True, 3, "confirmed", ["two_lab_dates", "code_and_lab"]),
    ],
)
def test_classify(has_code: bool, dates: int, tier: str, rules: list[str]) -> None:
    assert classify(has_code, dates) == (tier, rules)


def test_code_groups_exclude_prediabetes() -> None:
    assert "prediabetes" not in CASE_TIERS["code_groups"]
    assert set(CASE_TIERS["code_groups"]) == set(CODE_GROUPS) - {"prediabetes"}


def test_rule_text_states_the_threshold() -> None:
    threshold = f"{CASE_TIERS['hba1c_threshold']:g}"
    for spec in CASE_TIERS["tiers"]:
        for rule in spec["rules"]:
            if rule["min_dates"] or rule["max_dates"] == 0:
                assert threshold in rule["text"], rule["id"]


# --- One constructed patient per rule, plus edge cases ---


@pytest.fixture(scope="module")
def tiny() -> duckdb.DuckDBPyConnection:
    return tiny_db(
        labs=[
            # Two qualifying dates, no code.
            ("two-dates", "2020-01-01", "7.0"),
            ("two-dates", "2021-01-07", "6.6"),
            # Code plus one qualifying result.
            ("code-and-lab", "2020-05-01", "6.9"),
            # One qualifying result, no code.
            ("one-lab", "2020-02-02", "8.1"),
            ("one-lab", "2020-08-02", "5.9"),
            # Two qualifying results on the same date, no code: one date, so probable.
            ("same-day", "2020-03-03 08:00", "7.4"),
            ("same-day", "2020-03-03 20:00", "7.4"),
            # Code plus a below-threshold result: probable, from the code alone.
            ("code-low-lab", "2020-04-04", "6.4"),
            # Prediabetes code plus a normal result.
            ("prediabetes", "2020-06-06", "5.8"),
        ],
        conditions=[
            ("code-and-lab", OTHER_COMPLICATION, "2019-01-01"),
            ("code-only", DIAGNOSIS, "2018-01-01"),
            ("code-low-lab", COMPLICATION, "2019-06-01"),
            ("prediabetes", PREDIABETES, "2017-01-01"),
        ],
        patients=["nothing"],
    )


@pytest.mark.parametrize(
    ("patient", "tier", "rules"),
    [
        ("two-dates", "confirmed", ["two_lab_dates"]),
        ("code-and-lab", "confirmed", ["code_and_lab"]),
        ("code-only", "probable", ["code_only"]),
        ("one-lab", "probable", ["one_lab_date_only"]),
        ("same-day", "probable", ["one_lab_date_only"]),
        ("code-low-lab", "probable", ["code_only"]),
        ("prediabetes", "not_a_case", ["no_evidence"]),
        ("nothing", "not_a_case", ["no_evidence"]),
    ],
)
def test_constructed_patients(
    tiny: duckdb.DuckDBPyConnection, patient: str, tier: str, rules: list[str]
) -> None:
    assert tiers_of(tiny)[patient] == (tier, rules)
    assert patient_tier(tiny, patient).tier == tier


def test_evidence_shows_the_rows_behind_the_tier(tiny: duckdb.DuckDBPyConnection) -> None:
    def rows(patient: str) -> list[tuple[str, str, str | None]]:
        return [(e.table, e.date, e.value) for e in patient_tier(tiny, patient).evidence]

    assert rows("two-dates") == [
        ("observations", "2020-01-01", "7.0"),
        ("observations", "2021-01-07", "6.6"),
    ]
    assert rows("code-and-lab") == [
        ("conditions", "2019-01-01", None),
        ("observations", "2020-05-01", "6.9"),
    ]
    # The below-threshold result and the prediabetes code are not evidence.
    assert rows("code-low-lab") == [("conditions", "2019-06-01", None)]
    assert rows("prediabetes") == []
    assert rows("nothing") == []


def test_summary_counts_add_up(tiny: duckdb.DuckDBPyConnection) -> None:
    result = build_tiers(tiny)
    counts = {s.tier: s.count for s in result.tiers}

    assert counts == {"confirmed": 2, "probable": 4, "not_a_case": 2}
    assert sum(counts.values()) == result.population == 8


# --- Real data ---


def test_real_data_tiers(con: duckdb.DuckDBPyConnection) -> None:
    result = build_tiers(con)
    summary = {s.tier: (s.count, s.rule_counts) for s in result.tiers}

    assert summary == {
        "confirmed": (41, {"two_lab_dates": 35, "code_and_lab": 41}),
        "probable": (128, {"code_only": 128, "one_lab_date_only": 0}),
        "not_a_case": (984, {"no_evidence": 984}),
    }
    assert result.population == 1153


def test_tiers_agree_with_the_cohort_builder(con: duckdb.DuckDBPyConnection) -> None:
    by_tier: dict[str, set[str]] = {}
    for patient in build_tiers(con).patients:
        by_tier.setdefault(patient.tier, set()).add(patient.id)
    coded = set(
        build_cohort(
            con,
            Judgments(
                evidence="codes",
                include_diagnosis=True,
                include_complications=True,
                include_other_complications=True,
            ),
        ).evidence_by_patient
    )
    high = set(build_cohort(con, PRESETS["hba1c"].judgments).evidence_by_patient)
    confirmed_labs = set(
        build_cohort(
            con, Judgments(evidence="labs", hba1c_threshold=6.5, hba1c_confirmation="two_dates")
        ).evidence_by_patient
    )

    assert by_tier["confirmed"] == confirmed_labs | (coded & high)
    assert by_tier["probable"] == (coded - high) | (high - coded - confirmed_labs)
    assert by_tier["confirmed"] | by_tier["probable"] == coded | high


def test_prediabetes_only_patients_are_not_cases(con: duckdb.DuckDBPyConnection) -> None:
    prediabetes = set(
        build_cohort(con, Judgments(evidence="codes", include_prediabetes=True)).evidence_by_patient
    )
    tiers = tiers_of(con)
    prediabetes_only = {p for p in prediabetes if not patient_tier(con, p).evidence}

    assert len(prediabetes_only) == 305
    assert {tiers[p][0] for p in prediabetes_only} == {"not_a_case"}


def test_patient_tier_matches_the_list(con: duckdb.DuckDBPyConnection) -> None:
    result = build_tiers(con)
    for tier in ("confirmed", "probable"):
        patient = next(p for p in result.patients if p.tier == tier)
        detail = patient_tier(con, patient.id)
        assert (detail.tier, detail.rules) == (patient.tier, patient.rules)
        assert len(detail.evidence) == patient.evidence_rows


# --- API ---


def test_api_tiers() -> None:
    with TestClient(app) as client:
        body = client.get("/tiers").json()
        confirmed = next(p for p in body["patients"] if p["tier"] == "confirmed")
        detail = client.get(f"/tiers/patients/{confirmed['id']}").json()
        missing = client.get("/tiers/patients/nobody")

    assert [t["count"] for t in body["tiers"]] == [41, 128, 984]
    assert body["rules"] == CASE_TIERS
    assert detail["tier"] == "confirmed"
    assert {row["table"] for row in detail["evidence"]} == {"conditions", "observations"}
    assert missing.status_code == 404
