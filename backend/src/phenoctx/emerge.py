"""The published eMERGE type 2 diabetes algorithm, translated to this data's codes.

docs/emerge_t2dm.md is the algorithm as published. docs/emerge_mapping.md explains each choice here.
"""

from itertools import groupby
from typing import Literal

import duckdb
from pydantic import BaseModel
from typing_extensions import TypedDict  # pydantic needs this version on Python < 3.12

Table = Literal["conditions", "medications", "observations", "devices", "encounters"]


class CodeSet(TypedDict):
    """One published code list, and the codes in this data that implement it."""

    table: Table
    published: str
    source: str
    # Code to description, copied from the data. Empty means the data has no equivalent.
    codes: dict[str, str]
    rationale: str


class Unavailable(TypedDict):
    """A published criterion, or part of one, that this data can't fully implement."""

    criterion: str
    missing: str
    handling: str


# Codes for the same idea share a set even when the published list splits them, as long as every
# rule uses them together.
CODE_SETS: dict[str, CodeSet] = {
    "type_1_diagnosis": {
        "table": "conditions",
        "published": "ICD-9-CM 250.x1, 250.x3",
        "source": "PheKB Table 3",
        "codes": {},
        "rationale": (
            "No type 1 diabetes code exists in this data, so the exclusion is implemented but "
            "removes nobody. SNOMED 46635009 is checked for, see TYPE_1_SNOMED."
        ),
    },
    "type_2_diagnosis": {
        "table": "conditions",
        "published": "ICD-9-CM 250.x0, 250.x2, except 250.10 and 250.12",
        "source": "PheKB Table 4",
        "codes": {
            "44054006": "Diabetes mellitus type 2 (disorder)",
            "90781000119102": "Microalbuminuria due to type 2 diabetes mellitus (disorder)",
            "157141000119108": "Proteinuria due to type 2 diabetes mellitus (disorder)",
            "368581000119106": "Neuropathy due to type 2 diabetes mellitus (disorder)",
            "97331000119101": (
                "Macular edema and retinopathy due to type 2 diabetes mellitus (disorder)"
            ),
            "1551000119108": (
                "Nonproliferative diabetic retinopathy due to type II diabetes mellitus"
            ),
            "127013003": "Disorder of kidney due to diabetes mellitus (disorder)",
        },
        "rationale": (
            "250.x0 and 250.x2 cover type 2 diabetes with and without complications: 250.4 renal, "
            "250.5 ophthalmic, 250.6 neurological. ICD-9-CM defines those fifth digits as 'type II "
            "or unspecified type', so the kidney code, which names no type, belongs here too."
        ),
    },
    "other_control_diagnosis": {
        "table": "conditions",
        "published": "ICD-9-CM 790.2, 790.21, 790.22, 790.29, 648.0x, 648.8x, 791.5, 277.7",
        "source": "PheKB Table 9, without 250.xx, V18.0 and V77.1",
        "codes": {
            "714628002": "Prediabetes (finding)",
            "80394007": "Hyperglycemia (disorder)",
            "237602007": "Metabolic syndrome X (disorder)",
        },
        "rationale": (
            "ICD-9-CM files prediabetes and hyperglycemia under 790.29, and dysmetabolic syndrome "
            "X is 277.7. Gestational diabetes and glycosuria have no condition code in this data."
        ),
    },
    "type_2_medication": {
        "table": "medications",
        "published": "17 RxNorm ingredient entries, including metformin 6809",
        "source": "PheKB Table 6",
        "codes": {
            "860975": "24 HR Metformin hydrochloride 500 MG Extended Release Oral Tablet",
        },
        "rationale": "RxNorm gives this product's ingredient as metformin, 6809.",
    },
    "insulin": {
        "table": "medications",
        "published": "8 RxNorm insulin codes, and pramlintide 139953",
        "source": "PheKB Table 5",
        "codes": {
            "106892": (
                "insulin isophane  human 70 UNT/ML / insulin  regular  human 30 UNT/ML "
                "Injectable Suspension [Humulin]"
            ),
            "311034": "insulin  regular  human 100 UNT/ML Injectable Solution",
        },
        "rationale": (
            "Matched on the published generic name, 'insulin'. RxNorm's current ingredient codes "
            "for these products, 1605101 and 253182, aren't among the 8 published codes."
        ),
    },
    "random_glucose": {
        "table": "observations",
        "published": "LOINC 2339-0, 2345-7",
        "source": "PheKB Table 7",
        "codes": {
            "2339-0": "Glucose [Mass/volume] in Blood",
            "2345-7": "Glucose [Mass/volume] in Serum or Plasma",
        },
        "rationale": "The same LOINC codes.",
    },
    "fasting_glucose": {
        "table": "observations",
        "published": "LOINC 1558-6",
        "source": "PheKB Table 7",
        "codes": {},
        "rationale": "No fasting glucose exists in this data.",
    },
    "hba1c": {
        "table": "observations",
        "published": "LOINC 4548-4, 17856-6, 4549-2, 17855-8",
        "source": "PheKB Table 7",
        "codes": {"4548-4": "Hemoglobin A1c/Hemoglobin.total in Blood"},
        "rationale": "The same LOINC code. The other three don't occur.",
    },
    "diabetic_supplies": {
        "table": "devices",
        "published": "RxNorm codes for blood glucose meters, sensors and insulin syringes",
        "source": "PheKB Table 8",
        "codes": {"337414009": "Blood glucose meter (physical object)"},
        "rationale": (
            "The meter matches. Test strips and lancets aren't in the published list. The data's "
            "syringe code doesn't say insulin."
        ),
    },
}

# SNOMED for type 1 diabetes, as listed in the 2025 PheKB algorithm. It isn't in CODE_SETS["codes"]
# because those are codes that occur in the data, but the evaluator still looks for it.
TYPE_1_SNOMED = "46635009"

# Liraglutide is a diabetes drug but isn't on the published list, so no rule uses it. The
# comparison needs it to say who is on any diabetes medication.
UNLISTED_MEDICATIONS = {"897122": "3 ML liraglutide 6 MG/ML Pen Injector"}

# An in-person outpatient visit with a clinician: these encounter classes, except the listed codes.
VISIT_CLASSES = ("ambulatory", "outpatient", "wellness")
NOT_IN_PERSON_VISITS = {
    "448337001": "Telemedicine consultation with patient (procedure)",
    "308646001": "Death Certification",
}

UNAVAILABLE: list[Unavailable] = [
    {
        "criterion": "Type 1 exclusion, all case paths",
        "missing": "No type 1 diagnosis occurs in the data.",
        "handling": "Evaluated as published. It removes nobody.",
    },
    {
        "criterion": "Fasting glucose, in both abnormal lab rules",
        "missing": "No fasting glucose test occurs, and no result records fasting status.",
        "handling": (
            "Every glucose result is treated as random, which is what Kho et al. assumed when "
            "fasting status was unavailable. The fasting cut-offs are kept but never apply."
        ),
    },
    {
        "criterion": "Physician-entered diagnosis, case path 5",
        "missing": "Nothing records who entered a diagnosis.",
        "handling": (
            "Every conditions row counts, because each belongs to an encounter and billing is in "
            "separate files. Each code appears once per patient, so two dates need two codes and "
            "path 5 will find fewer patients than it would in real records."
        ),
    },
    {
        "criterion": "Family history of diabetes, control criterion C6 and code V18.0",
        "missing": "The data has no family history.",
        "handling": (
            "Treated as none, which is the published default for a missing value. C6 excludes "
            "nobody, so controls may include people a real site would exclude."
        ),
    },
    {
        "criterion": "Screening for diabetes, code V77.1 in control criterion C4",
        "missing": "No condition code for screening occurs.",
        "handling": (
            "Not applied. Prenatal urine tests for glucose or diabetes are recorded as procedures. "
            "V77.1 is a diagnosis code, so they aren't substituted for it."
        ),
    },
    {
        "criterion": "Insulin syringes, control criterion C5",
        "missing": "The data has only a generic syringe, for 2 patients.",
        "handling": "Not mapped. Insulin itself is covered by the medication rule.",
    },
]


# --- The rules ---

Status = Literal["case", "control", "neither"]

# A result at or above these values is abnormal. One result is enough.
CASE_LAB_CUTOFFS = {"random_glucose": 200.0, "fasting_glucose": 125.0, "hba1c": 6.5}
CONTROL_LAB_CUTOFFS = {"random_glucose": 110.0, "fasting_glucose": 110.0, "hba1c": 6.0}


class CasePath(TypedDict):
    """A patient matches when every condition holds. `insulin` None means it isn't checked."""

    id: str
    text: str
    type_2_code: bool
    insulin: bool | None
    type_2_medication: bool
    # The first type 2 medication date must be strictly before the first insulin date.
    medication_first: bool
    min_abnormal_labs: int
    min_type_2_dates: int


class ControlCriterion(TypedDict):
    """Holds when the named count in `Facts` is in range."""

    id: str
    text: str
    fact: str
    minimum: int
    maximum: int | None


# Any type 1 code, ever, rules a patient out of every path. The paths can't overlap, and a test
# checks that.
CASE_PATHS: list[CasePath] = [
    {
        "id": "path_1",
        "text": "Type 2 code, and a type 2 medication started before insulin",
        "type_2_code": True,
        "insulin": True,
        "type_2_medication": True,
        "medication_first": True,
        "min_abnormal_labs": 0,
        "min_type_2_dates": 0,
    },
    {
        "id": "path_2",
        "text": "Type 2 code and a type 2 medication, no insulin",
        "type_2_code": True,
        "insulin": False,
        "type_2_medication": True,
        "medication_first": False,
        "min_abnormal_labs": 0,
        "min_type_2_dates": 0,
    },
    {
        "id": "path_3",
        "text": "Type 2 code and an abnormal lab, no diabetes medication",
        "type_2_code": True,
        "insulin": False,
        "type_2_medication": False,
        "medication_first": False,
        "min_abnormal_labs": 1,
        "min_type_2_dates": 0,
    },
    {
        "id": "path_4",
        "text": "Type 2 medication and an abnormal lab, no type 2 code",
        "type_2_code": False,
        "insulin": None,
        "type_2_medication": True,
        "medication_first": False,
        "min_abnormal_labs": 1,
        "min_type_2_dates": 0,
    },
    {
        "id": "path_5",
        "text": "Type 2 codes on two or more dates and insulin, no type 2 medication",
        "type_2_code": True,
        "insulin": True,
        "type_2_medication": False,
        "medication_first": False,
        "min_abnormal_labs": 0,
        "min_type_2_dates": 2,
    },
]

# A control must meet all six.
CONTROL_CRITERIA: list[ControlCriterion] = [
    {
        "id": "C1",
        "text": "In-person visits on two or more dates",
        "fact": "visit_dates",
        "minimum": 2,
        "maximum": None,
    },
    {
        "id": "C2",
        "text": "At least one glucose test",
        "fact": "glucose_tests",
        "minimum": 1,
        "maximum": None,
    },
    {
        "id": "C3",
        "text": "No glucose at or above 110 mg/dl and no HbA1c at or above 6.0%",
        "fact": "control_abnormal_labs",
        "minimum": 0,
        "maximum": 0,
    },
    {
        "id": "C4",
        "text": "No diabetes or related diagnosis code",
        "fact": "control_diagnoses",
        "minimum": 0,
        "maximum": 0,
    },
    {
        "id": "C5",
        "text": "No type 2 medication, insulin or diabetic supplies",
        "fact": "control_treatments",
        "minimum": 0,
        "maximum": 0,
    },
    {
        "id": "C6",
        "text": "No family history of diabetes",
        "fact": "family_history",
        "minimum": 0,
        "maximum": 0,
    },
]


# --- The evaluator ---


class EmergeEvidence(BaseModel):
    """One source row. `row` is the line number in `table`'s CSV.

    `roles` says how the rules use it: its code set or "visit", plus "case_abnormal_lab" and
    "control_abnormal_lab" for results over those cut-offs.
    """

    table: Table
    row: int
    code: str
    description: str
    value: str | None
    units: str | None
    date: str
    roles: list[str]


class Facts(BaseModel):
    """Everything the rules look at for one patient. Dates are calendar dates, YYYY-MM-DD."""

    type_1_codes: int = 0
    type_2_dates: int = 0
    first_type_2_medication: str | None = None
    first_insulin: str | None = None
    case_abnormal_labs: int = 0
    visit_dates: int = 0  # Counted only up to 2, which is all the rule needs.
    glucose_tests: int = 0
    control_abnormal_labs: int = 0
    control_diagnoses: int = 0
    control_treatments: int = 0
    family_history: int = 0  # Always 0, the published default when it isn't recorded.


class EmergePatient(BaseModel):
    """`path` is set for cases. `failed_controls` lists the control criteria not met."""

    id: str
    status: Status
    path: str | None
    failed_controls: list[str]
    facts: Facts
    evidence: list[EmergeEvidence]


# The first visit on each of a patient's first two in-person visit dates. Also used to build the
# extract, so both answer the visit rule from the same rows.
FIRST_VISITS = f"""
    SELECT START, PATIENT, ENCOUNTERCLASS, CODE, DESCRIPTION, source_line FROM (
        SELECT *,
            dense_rank() OVER (PARTITION BY PATIENT ORDER BY CAST(START AS DATE)) AS d,
            row_number() OVER (
                PARTITION BY PATIENT, CAST(START AS DATE) ORDER BY START, source_line
            ) AS n
        FROM encounters
        WHERE ENCOUNTERCLASS IN ({", ".join(f"'{name}'" for name in VISIT_CLASSES)})
          AND CODE NOT IN ({", ".join(f"'{code}'" for code in NOT_IN_PERSON_VISITS)})
    ) WHERE d <= 2 AND n = 1
"""

_ROWS = f"""
    SELECT * FROM (
        SELECT PATIENT, 'conditions' AS source, source_line, CODE, DESCRIPTION,
               NULL AS value, NULL AS units, CAST(START AS VARCHAR) AS day
        FROM conditions WHERE list_contains($conditions, CODE)
        UNION ALL
        SELECT PATIENT, 'medications', source_line, CODE, DESCRIPTION, NULL, NULL,
               strftime(START, '%Y-%m-%d')
        FROM medications WHERE list_contains($medications, CODE)
        UNION ALL
        SELECT PATIENT, 'observations', source_line, CODE, DESCRIPTION, VALUE, UNITS,
               strftime(DATE, '%Y-%m-%d')
        FROM observations WHERE list_contains($observations, CODE)
        UNION ALL
        SELECT PATIENT, 'devices', source_line, CODE, DESCRIPTION, NULL, NULL,
               strftime(START, '%Y-%m-%d')
        FROM devices WHERE list_contains($devices, CODE)
        UNION ALL
        SELECT PATIENT, 'encounters', source_line, CODE, DESCRIPTION, NULL, NULL,
               strftime(START, '%Y-%m-%d')
        FROM ({FIRST_VISITS})
    )
    WHERE $patient IS NULL OR PATIENT = $patient
    ORDER BY PATIENT, day, source, source_line
"""

_CONTROL_DIAGNOSES = {"type_1_diagnosis", "type_2_diagnosis", "other_control_diagnosis"}
_CONTROL_TREATMENTS = {"type_2_medication", "insulin", "diabetic_supplies"}
_GLUCOSE = {"random_glucose", "fasting_glucose"}
_LAB_TESTS = _GLUCOSE | {"hba1c"}


def set_of_code() -> dict[tuple[str, str], str]:
    """Return (table, code) to the name of its code set, for every code the rules use."""
    sets = {
        (spec["table"], code): name for name, spec in CODE_SETS.items() for code in spec["codes"]
    }
    sets["conditions", TYPE_1_SNOMED] = "type_1_diagnosis"
    return sets


def _roles(name: str, value: str | None) -> list[str]:
    roles = [name]
    if name in _LAB_TESTS:
        try:
            number = float(value or "")
        except ValueError:
            return roles
        if number >= CASE_LAB_CUTOFFS[name]:
            roles.append("case_abnormal_lab")
        if number >= CONTROL_LAB_CUTOFFS[name]:
            roles.append("control_abnormal_lab")
    return roles


def _facts(rows: list[EmergeEvidence]) -> Facts:
    def having(*roles: str) -> list[EmergeEvidence]:
        return [row for row in rows if not set(roles).isdisjoint(row.roles)]

    def first(role: str) -> str | None:
        return min((row.date for row in having(role)), default=None)

    return Facts(
        type_1_codes=len(having("type_1_diagnosis")),
        type_2_dates=len({row.date for row in having("type_2_diagnosis")}),
        first_type_2_medication=first("type_2_medication"),
        first_insulin=first("insulin"),
        case_abnormal_labs=len(having("case_abnormal_lab")),
        visit_dates=len({row.date for row in having("visit")}),
        glucose_tests=len(having(*_GLUCOSE)),
        control_abnormal_labs=len(having("control_abnormal_lab")),
        control_diagnoses=len(having(*_CONTROL_DIAGNOSES)),
        control_treatments=len(having(*_CONTROL_TREATMENTS)),
    )


def _matches(path: CasePath, facts: Facts) -> bool:
    medication, insulin = facts.first_type_2_medication, facts.first_insulin
    if path["type_2_code"] != (facts.type_2_dates > 0):
        return False
    if path["insulin"] is not None and path["insulin"] != (insulin is not None):
        return False
    if path["type_2_medication"] != (medication is not None):
        return False
    if path["medication_first"] and not (medication and insulin and medication < insulin):
        return False
    return (
        facts.case_abnormal_labs >= path["min_abnormal_labs"]
        and facts.type_2_dates >= path["min_type_2_dates"]
    )


def matching_paths(facts: Facts) -> list[str]:
    """Return every case path that matches. There is never more than one."""
    if facts.type_1_codes:
        return []
    return [path["id"] for path in CASE_PATHS if _matches(path, facts)]


def failed_controls(facts: Facts) -> list[str]:
    """Return the control criteria that aren't met. Empty means the patient is a control."""
    failed = []
    for rule in CONTROL_CRITERIA:
        count = getattr(facts, rule["fact"])
        if count < rule["minimum"] or (rule["maximum"] is not None and count > rule["maximum"]):
            failed.append(rule["id"])
    return failed


def _deciding_roles(status: Status, path_id: str | None) -> set[str]:
    """Return the roles whose rows explain the result."""
    if status == "control":
        return {"visit", *_LAB_TESTS}
    if status == "neither":
        # What stopped them being a control, which includes everything a case path looks at. Missing
        # visits or glucose tests have no row to show, so they appear only in `failed_controls`.
        return {*_CONTROL_DIAGNOSES, *_CONTROL_TREATMENTS, "control_abnormal_lab"}
    path = next(path for path in CASE_PATHS if path["id"] == path_id)
    used = {
        "type_2_diagnosis": path["type_2_code"],
        "insulin": path["insulin"],
        "type_2_medication": path["type_2_medication"],
        "case_abnormal_lab": path["min_abnormal_labs"] > 0,
    }
    return {role for role, needed in used.items() if needed}


def evaluate_rows(patient_id: str, rows: list[EmergeEvidence]) -> EmergePatient:
    facts = _facts(rows)
    path = next(iter(matching_paths(facts)), None)
    failed = failed_controls(facts)
    status: Status = "case" if path else "neither" if failed else "control"
    roles = _deciding_roles(status, path)
    return EmergePatient(
        id=patient_id,
        status=status,
        path=path,
        failed_controls=failed,
        facts=facts,
        evidence=[row for row in rows if not roles.isdisjoint(row.roles)],
    )


def rows_by_patient(
    con: duckdb.DuckDBPyConnection, patient_id: str | None
) -> dict[str, list[EmergeEvidence]]:
    sets = set_of_code()
    params: dict[str, object] = {"patient": patient_id}
    for table in ("conditions", "medications", "observations", "devices"):
        params[table] = [code for source, code in sets if source == table]

    by_patient = {}
    for patient, group in groupby(con.execute(_ROWS, params).fetchall(), key=lambda row: row[0]):
        by_patient[patient] = [
            EmergeEvidence(
                table=table,
                row=line,
                code=code,
                description=description,
                value=value,
                units=units,
                date=day,
                roles=_roles("visit" if table == "encounters" else sets[table, code], value),
            )
            for _, table, line, code, description, value, units, day in group
        ]
    return by_patient


def evaluate_all(con: duckdb.DuckDBPyConnection) -> list[EmergePatient]:
    """Run the algorithm on every patient."""
    rows = rows_by_patient(con, None)
    ids = [row[0] for row in con.execute("SELECT Id FROM patients ORDER BY Id").fetchall()]
    return [evaluate_rows(patient_id, rows.get(patient_id, [])) for patient_id in ids]


def evaluate_patient(con: duckdb.DuckDBPyConnection, patient_id: str) -> EmergePatient:
    """Run the algorithm on one patient. The caller checks that the patient exists."""
    return evaluate_rows(patient_id, rows_by_patient(con, patient_id).get(patient_id, []))


# --- The summary the app shows ---


class PathSummary(BaseModel):
    id: str
    text: str
    count: int


class CriterionSummary(BaseModel):
    """`failed` counts the "neither" patients who don't meet it, `only` those failing just this."""

    id: str
    text: str
    failed: int
    only: int


class PatientSummary(BaseModel):
    id: str
    status: Status
    path: str | None
    failed_controls: list[str]
    has_type_2_code: bool
    evidence_rows: int


class EmergeResult(BaseModel):
    population: int
    counts: dict[Status, int]
    paths: list[PathSummary]
    criteria: list[CriterionSummary]
    patients: list[PatientSummary]


def summarize(con: duckdb.DuckDBPyConnection) -> EmergeResult:
    """Run the algorithm on every patient and count the results."""
    results = evaluate_all(con)
    failed = [p.failed_controls for p in results if p.status == "neither"]
    return EmergeResult(
        population=len(results),
        counts={
            status: sum(p.status == status for p in results)
            for status in ("case", "control", "neither")
        },
        paths=[
            PathSummary(
                id=path["id"],
                text=path["text"],
                count=sum(p.path == path["id"] for p in results),
            )
            for path in CASE_PATHS
        ],
        criteria=[
            CriterionSummary(
                id=rule["id"],
                text=rule["text"],
                failed=sum(rule["id"] in ids for ids in failed),
                only=sum(ids == [rule["id"]] for ids in failed),
            )
            for rule in CONTROL_CRITERIA
        ],
        patients=[
            PatientSummary(
                id=p.id,
                status=p.status,
                path=p.path,
                failed_controls=p.failed_controls,
                has_type_2_code=p.facts.type_2_dates > 0,
                evidence_rows=len(p.evidence),
            )
            for p in results
        ],
    )
