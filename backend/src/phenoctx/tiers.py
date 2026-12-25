"""Classify every patient as a confirmed, probable, or non-case of diabetes.

The rules are data, in `CASE_TIERS`. The evidence comes from the same queries as the cohort
builder, so a tier's rows are exactly the rows the explorer shows for the matching definition.
"""

from typing import Literal

import duckdb
from pydantic import BaseModel
from typing_extensions import TypedDict  # pydantic needs this version on Python < 3.12

from phenoctx.cohort import Evidence, Judgments, build_cohort, patient_evidence

Tier = Literal["confirmed", "probable", "not_a_case"]


class Rule(TypedDict):
    """A patient matches when both facts are in range. `has_code` None means either value."""

    id: str
    text: str
    has_code: bool | None
    min_dates: int
    max_dates: int | None


class TierSpec(TypedDict):
    tier: Tier
    label: str
    rules: list[Rule]


class CaseTiers(TypedDict):
    hba1c_threshold: float
    code_groups: list[str]
    tiers: list[TierSpec]


# Each patient is reduced to two facts:
#   has_code         any condition row in `code_groups` (diagnosis or complication, never
#                    prediabetes)
#   qualifying_dates the number of distinct calendar dates with an HbA1c >= `hba1c_threshold`
# Tiers are tried in order and the first with a matching rule wins. Every combination of the two
# facts matches exactly one tier, and a test checks that. So "not a case" is written as a rule
# too, rather than left as a fallback that could quietly swallow a gap.
CASE_TIERS: CaseTiers = {
    "hba1c_threshold": 6.5,
    "code_groups": ["diagnosis", "complications", "other_complications"],
    "tiers": [
        {
            "tier": "confirmed",
            "label": "Confirmed",
            "rules": [
                {
                    "id": "two_lab_dates",
                    "text": "Two HbA1c results at or above 6.5% on different dates",
                    "has_code": None,
                    "min_dates": 2,
                    "max_dates": None,
                },
                {
                    "id": "code_and_lab",
                    "text": (
                        "A diabetes diagnosis or complication code, and an HbA1c at or above 6.5%"
                    ),
                    "has_code": True,
                    "min_dates": 1,
                    "max_dates": None,
                },
            ],
        },
        {
            "tier": "probable",
            "label": "Probable",
            "rules": [
                {
                    "id": "code_only",
                    "text": (
                        "A diabetes diagnosis or complication code, but no HbA1c at or above 6.5%"
                    ),
                    "has_code": True,
                    "min_dates": 0,
                    "max_dates": 0,
                },
                {
                    "id": "one_lab_date_only",
                    "text": "An HbA1c at or above 6.5% on one date only, and no diabetes code",
                    "has_code": False,
                    "min_dates": 1,
                    "max_dates": 1,
                },
            ],
        },
        {
            "tier": "not_a_case",
            "label": "Not a case",
            "rules": [
                {
                    "id": "no_evidence",
                    "text": (
                        "No diabetes code and no HbA1c at or above 6.5%. "
                        "Prediabetes alone lands here"
                    ),
                    "has_code": False,
                    "min_dates": 0,
                    "max_dates": 0,
                },
            ],
        },
    ],
}


def _code_judgments() -> Judgments:
    return Judgments(
        evidence="codes", **{f"include_{group}": True for group in CASE_TIERS["code_groups"]}
    )


def _lab_judgments() -> Judgments:
    return Judgments(evidence="labs", hba1c_threshold=CASE_TIERS["hba1c_threshold"])


def _matches(rule: Rule, has_code: bool, qualifying_dates: int) -> bool:
    if rule["has_code"] is not None and rule["has_code"] != has_code:
        return False
    if qualifying_dates < rule["min_dates"]:
        return False
    return rule["max_dates"] is None or qualifying_dates <= rule["max_dates"]


def classify(has_code: bool, qualifying_dates: int) -> tuple[Tier, list[str]]:
    """Return the tier and every rule in it that matches. Raises if no tier matches."""
    for spec in CASE_TIERS["tiers"]:
        matched = [r["id"] for r in spec["rules"] if _matches(r, has_code, qualifying_dates)]
        if matched:
            return spec["tier"], matched
    raise ValueError(f"No tier for has_code={has_code}, qualifying_dates={qualifying_dates}")


class TierPatient(BaseModel):
    id: str
    tier: Tier
    rules: list[str]
    has_code: bool
    qualifying_dates: int
    evidence_rows: int


class TierSummary(BaseModel):
    tier: Tier
    label: str
    count: int
    rule_counts: dict[str, int]


class TierResult(BaseModel):
    population: int
    rules: CaseTiers
    tiers: list[TierSummary]
    patients: list[TierPatient]


class TierEvidence(BaseModel):
    patient_id: str
    tier: Tier
    rules: list[str]
    evidence: list[Evidence]


def _facts(evidence: list[Evidence]) -> tuple[bool, int]:
    has_code = any(row.table == "conditions" for row in evidence)
    dates = {row.date for row in evidence if row.table == "observations"}
    return has_code, len(dates)


def build_tiers(con: duckdb.DuckDBPyConnection) -> TierResult:
    """Classify every patient, with the number of rows behind each classification."""
    codes = build_cohort(con, _code_judgments()).evidence_by_patient
    labs = build_cohort(con, _lab_judgments()).evidence_by_patient
    ids = [row[0] for row in con.execute("SELECT Id FROM patients ORDER BY Id").fetchall()]

    patients: list[TierPatient] = []
    for patient_id in ids:
        rows = codes.get(patient_id, []) + labs.get(patient_id, [])
        has_code, dates = _facts(rows)
        tier, rules = classify(has_code, dates)
        patients.append(
            TierPatient(
                id=patient_id,
                tier=tier,
                rules=rules,
                has_code=has_code,
                qualifying_dates=dates,
                evidence_rows=len(rows),
            )
        )

    summaries = []
    for spec in CASE_TIERS["tiers"]:
        members = [p for p in patients if p.tier == spec["tier"]]
        summaries.append(
            TierSummary(
                tier=spec["tier"],
                label=spec["label"],
                count=len(members),
                rule_counts={
                    rule["id"]: sum(rule["id"] in p.rules for p in members)
                    for rule in spec["rules"]
                },
            )
        )
    return TierResult(population=len(ids), rules=CASE_TIERS, tiers=summaries, patients=patients)


def patient_tier(con: duckdb.DuckDBPyConnection, patient_id: str) -> TierEvidence:
    """Return one patient's tier and the code and HbA1c rows that put them there."""
    rows = patient_evidence(con, _code_judgments(), patient_id) + patient_evidence(
        con, _lab_judgments(), patient_id
    )
    rows.sort(key=lambda row: (row.date, row.table, row.row))
    tier, rules = classify(*_facts(rows))
    return TierEvidence(patient_id=patient_id, tier=tier, rules=rules, evidence=rows)
