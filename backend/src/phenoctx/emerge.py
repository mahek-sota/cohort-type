"""The published eMERGE type 2 diabetes algorithm, translated to this data's codes.

docs/emerge_t2dm.md is the algorithm as published. docs/emerge_mapping.md explains each choice here.
"""

from typing import Literal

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
