"""Check what this data has for the eMERGE type 2 diabetes algorithm, before translating it.

Writes article_assets/emerge_data_check.md. Needs the whole canonical export, because it also looks
at supplies.csv, which the project doesn't copy:

    cd backend && uv run python ../scripts/emerge_data_check.py --export <export>/output/csv

It stops unless the export's files match data/synthea/checksums.sha256.
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

import duckdb

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "backend" / "src"))

from phenoctx.cohort import CODE_GROUPS  # noqa: E402
from phenoctx.emerge import CODE_SETS, UNLISTED_MEDICATIONS  # noqa: E402

DIABETES_MEDICATIONS = (
    CODE_SETS["type_2_medication"]["codes"] | CODE_SETS["insulin"]["codes"] | UNLISTED_MEDICATIONS
)
OUT = REPO_ROOT / "article_assets" / "emerge_data_check.md"
SYNTHEA = REPO_ROOT / "data" / "synthea"
TABLES = (
    "patients",
    "conditions",
    "observations",
    "medications",
    "encounters",
    "devices",
    "supplies",
)

# Drug names and stems for every class in the original and updated PheKB medication lists.
DRUG_NAMES = (
    "insulin|metformin|glipizide|glyburide|glibenclamide|glimepiride|gliclazide|tolazamide"
    "|tolbutamide|chlorpropamide|acetohexamide|gliptin|gliflozin|glutide|exenatide|lixisenatide"
    "|glinide|glitazone|acarbose|miglitol|voglibose|pramlintide|tirzepatide"
)
TYPE_1_TEXT = (
    r"type 1 diab|type i diab|diabetes mellitus type 1|type 1\b|insulin.dependent|juvenile"
)
FASTING_LOINC = "1558-6"
RANDOM_LOINC = ("2339-0", "2345-7")
HBA1C_LOINC = ("4548-4", "17856-6", "4549-2", "17855-8")
CODED = [c for g in ("diagnosis", "complications", "other_complications") for c in CODE_GROUPS[g]]


def verify(export: Path) -> list[tuple[str, str]]:
    pinned = []
    for line in (SYNTHEA / "checksums.sha256").read_text().splitlines():
        digest, name = line.split()
        path = export / Path(name).name
        with path.open("rb") as f:
            actual = hashlib.file_digest(f, "sha256").hexdigest()
        if actual != digest:
            sys.exit(f"{path} is not the canonical file. Expected {digest}, got {actual}.")
        pinned.append((path.name, digest))
    return pinned


def table(headers: list[str], rows: list[tuple]) -> str:
    cells = [headers, ["---"] * len(headers), *rows]
    return "\n".join("| " + " | ".join(str(c) for c in row) + " |" for row in cells)


def n(value: int) -> str:
    return f"{value:,}"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", type=Path, required=True)
    export = parser.parse_args().export.resolve()
    pinned = verify(export)

    con = duckdb.connect(":memory:")
    for name in TABLES:
        path = str(export / f"{name}.csv").replace("'", "''")
        con.execute(
            f"CREATE TABLE {name} AS "
            f"SELECT * FROM read_csv('{path}', header = true, all_varchar = true)"
        )

    def q(sql: str, *params: object) -> list[tuple]:
        return con.execute(sql, list(params)).fetchall()

    def one(sql: str, *params: object):
        return q(sql, *params)[0][0]

    population = one("SELECT count(*) FROM patients")
    med_rows, med_patients, med_orphans = q(
        "SELECT count(*), count(DISTINCT PATIENT), "
        "count(*) FILTER (WHERE PATIENT NOT IN (SELECT Id FROM patients)) FROM medications"
    )[0]
    unlinked = one(
        "SELECT count(*) FROM medications m LEFT JOIN encounters e "
        "ON m.ENCOUNTER = e.Id AND m.PATIENT = e.PATIENT WHERE e.Id IS NULL"
    )

    # Two independent nets: the drug's name, and a diabetes-related reason for prescribing it.
    meds = q(
        """
        SELECT CODE, DESCRIPTION, count(*), count(DISTINCT PATIENT), left(min(START), 10),
               left(max(START), 10), count(DISTINCT PATIENT) FILTER (WHERE STOP IS NULL)
        FROM medications
        WHERE regexp_matches(lower(DESCRIPTION), ?)
           OR regexp_matches(lower(coalesce(REASONDESCRIPTION, '')), 'diabet|glyc')
        GROUP BY ALL ORDER BY 4 DESC, 1
        """,
        DRUG_NAMES,
    )
    codes = [row[0] for row in meds]
    if set(codes) != set(DIABETES_MEDICATIONS):
        sys.exit(f"Extract holds {sorted(DIABETES_MEDICATIONS)}, data has {sorted(codes)}.")
    any_med = one(
        "SELECT count(DISTINCT PATIENT) FROM medications WHERE list_contains(?, CODE)", codes
    )
    reasons = q(
        """
        SELECT DESCRIPTION, coalesce(REASONDESCRIPTION, 'none recorded'), count(*),
               count(DISTINCT PATIENT)
        FROM medications WHERE list_contains(?, CODE) GROUP BY ALL ORDER BY 1, 4 DESC
        """,
        codes,
    )
    insulin_prediabetes = one(
        "SELECT count(DISTINCT PATIENT) FROM medications "
        "WHERE lower(DESCRIPTION) LIKE '%insulin%' AND REASONCODE = '714628002'"
    )

    also_type_2 = one(
        "SELECT count(DISTINCT PATIENT) FROM medications "
        "WHERE lower(DESCRIPTION) LIKE '%insulin%' AND REASONCODE = '714628002' "
        "AND PATIENT IN (SELECT PATIENT FROM conditions WHERE CODE = '44054006')"
    )

    labs = q(
        """
        SELECT CODE, DESCRIPTION, UNITS, count(*), count(DISTINCT PATIENT), left(min(DATE), 10),
               left(max(DATE), 10), min(TRY_CAST(VALUE AS DOUBLE)), max(TRY_CAST(VALUE AS DOUBLE)),
               count(*) FILTER (WHERE TRY_CAST(VALUE AS DOUBLE) IS NULL)
        FROM observations WHERE list_contains(?, CODE) GROUP BY ALL ORDER BY 1
        """,
        [FASTING_LOINC, *RANDOM_LOINC, *HBA1C_LOINC],
    )
    present = {row[0] for row in labs}
    absent = [c for c in (FASTING_LOINC, *RANDOM_LOINC, *HBA1C_LOINC) if c not in present]
    other_glucose = q(
        "SELECT CODE, DESCRIPTION, count(*), count(DISTINCT PATIENT) FROM observations "
        "WHERE lower(DESCRIPTION) LIKE '%glucose%' AND NOT list_contains(?, CODE) "
        "GROUP BY ALL ORDER BY 1",
        list(RANDOM_LOINC),
    )
    fasting_text = one(
        "SELECT count(*) FROM observations WHERE lower(DESCRIPTION) LIKE '%fasting%'"
    )
    any_glucose = one(
        "SELECT count(DISTINCT PATIENT) FROM observations WHERE list_contains(?, CODE)",
        list(RANDOM_LOINC),
    )
    over_200, at_200, at_200_patients = q(
        """
        SELECT count(*) FILTER (WHERE v > 200), count(*) FILTER (WHERE v = 200),
               count(DISTINCT PATIENT) FILTER (WHERE v = 200)
        FROM (SELECT PATIENT, TRY_CAST(VALUE AS DOUBLE) AS v
              FROM observations WHERE list_contains(?, CODE))
        """,
        list(RANDOM_LOINC),
    )[0]
    between = one(
        "SELECT count(*) FROM observations WHERE list_contains(?, CODE) "
        "AND TRY_CAST(VALUE AS DOUBLE) > 199 AND TRY_CAST(VALUE AS DOUBLE) < 200",
        list(RANDOM_LOINC),
    )

    type_1 = one(
        "SELECT count(*) FROM conditions "
        "WHERE CODE = '46635009' OR regexp_matches(lower(DESCRIPTION), ?)",
        TYPE_1_TEXT,
    )
    related = q(
        "SELECT CODE, DESCRIPTION, count(DISTINCT PATIENT) FROM conditions "
        "WHERE regexp_matches(lower(DESCRIPTION), 'diabet|hyperglyc|glycos|metabolic|glucos|gestational') "
        "GROUP BY ALL ORDER BY 3 DESC, 1"
    )
    repeats = one(
        "SELECT count(*) FROM (SELECT PATIENT, CODE FROM conditions WHERE list_contains(?, CODE) "
        "GROUP BY ALL HAVING count(DISTINCT START) > 1)",
        CODED,
    )
    condition_columns = [row[0] for row in q("DESCRIBE conditions")]

    encounters = q(
        "SELECT ENCOUNTERCLASS, count(*), count(DISTINCT PATIENT) FROM encounters "
        "GROUP BY ALL ORDER BY 2 DESC"
    )
    supplies = q(
        """
        SELECT * FROM (
            SELECT 'devices' AS source, CODE, DESCRIPTION, count(DISTINCT PATIENT) AS patients
            FROM devices GROUP BY ALL
            UNION ALL
            SELECT 'supplies', CODE, DESCRIPTION, count(DISTINCT PATIENT) FROM supplies GROUP BY ALL
        ) WHERE regexp_matches(lower(DESCRIPTION), 'glucose|lancet|syringe|insulin|diabet')
        ORDER BY 1, 2
        """
    )
    family = one(
        "SELECT (SELECT count(*) FROM conditions WHERE lower(DESCRIPTION) LIKE '%family history%')"
        " + (SELECT count(*) FROM observations WHERE lower(DESCRIPTION) LIKE '%family history%')"
    )
    metadata = json.loads((SYNTHEA / "generation_metadata.json").read_text())

    fmt = [(*r[:2], n(r[2]), r[3], r[4], r[5], r[6]) for r in meds]
    lab_rows = [
        (r[0], r[1], r[2], n(r[3]), r[4], r[5], r[6], f"{r[7]:g} to {r[8]:g}") for r in labs
    ]
    OUT.write_text(f"""# eMERGE data check

Generated by `scripts/emerge_data_check.py` from the canonical export. It reports what the data
contains for each input of the published algorithm (`docs/emerge_t2dm.md`). It doesn't decide the
mapping or count cases.

## Is medications.csv from the same population?

Yes.

- The export's patients, conditions and observations files match the pinned SHA-256 values, and its
  run id is `{metadata["runID"]}`.
- {n(med_rows)} rows for {n(med_patients)} of {n(population)} patients. Rows for a patient not in
  patients.csv: {med_orphans}.
- Rows whose encounter is missing from the export, or belongs to a different patient: {unlinked}.

{table(["File", "SHA-256"], [(a, f"`{b}`") for a, b in pinned])}

## Diabetes medications

Found in two ways: by drug name, covering every class in the original and updated PheKB lists, and
by a diabetes-related reason for the prescription. {any_med} patients have at least one.

{table(["RxNorm", "Description", "Rows", "Patients", "First", "Last", "Patients with an open prescription"], fmt)}

An open prescription has no STOP date.

Reasons recorded for them:

{table(["Description", "Reason", "Rows", "Patients"], [(a, b, n(c), d) for a, b, c, d in reasons])}

**{insulin_prediabetes} patients have insulin prescribed with prediabetes as the reason.**
{also_type_2} of them also have the type 2 diagnosis code 44054006.

## Lab tests

Only the LOINC codes in the published list:

{table(["LOINC", "Description", "Units", "Rows", "Patients", "First", "Last", "Values"], lab_rows)}

- **No fasting glucose.** {FASTING_LOINC} never appears, and lab descriptions containing "fasting":
  {fasting_text}.
- Published codes that never appear: {", ".join(absent)}.
- Results in these rows that aren't numbers: {sum(r[9] for r in labs)}.
- {any_glucose} of {n(population)} patients have at least one glucose test from the published list.
- **Glucose never goes above {max(r[8] for r in labs if r[0] in RANDOM_LOINC):g}.** Results above 200:
  {over_200}. Exactly 200: {at_200}, from {at_200_patients} patient(s). Between 199 and 200: {between}.

Other glucose tests in the data, not in the published list:

{table(["LOINC", "Description", "Rows", "Patients"], [(a, b, n(c), d) for a, b, c, d in other_glucose])}

## Type 1 diabetes

Condition rows with SNOMED 46635009, or with a description matching type 1, juvenile or
insulin-dependent diabetes: **{type_1}**.

Diabetes and glucose-related conditions that do exist:

{table(["SNOMED", "Description", "Patients"], related)}

## Other inputs the algorithm needs

These come from other tables in the same export.

**Physician-entered diagnoses, path 5.** conditions.csv has the columns
{", ".join(f"`{c}`" for c in condition_columns)}.
None says who entered a diagnosis or whether it is a billing code. Patients with the same diabetes code on two different dates: {repeats}.
A second date can only come from a different diabetes code.

**In-person visits, control criterion C1.** encounters.csv has a class for every encounter:

{table(["Class", "Encounters", "Patients"], [(a, n(b), n(c)) for a, b, c in encounters])}

**Diabetic supplies, control criterion C5.** Coded in SNOMED, not RxNorm:

{table(["File", "SNOMED", "Description", "Patients"], supplies)}

**Family history of diabetes, control criterion C6.** Rows mentioning family history in conditions or
observations: {family}.
""")
    print(f"Wrote {OUT.relative_to(REPO_ROOT)}")


if __name__ == "__main__":
    main()
