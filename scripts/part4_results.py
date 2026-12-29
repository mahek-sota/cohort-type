"""Compare the published eMERGE algorithm with this project's own definitions.

Writes article_assets/part4_results.md. Run:

    cd backend && uv run python ../scripts/part4_results.py

It needs the full CSVs, because ages need birth dates, which the committed extract leaves out.
Counts come from the app's own code (`evaluate_all`, `build_cohort`, `build_tiers`). Sentences that
state a finding are backed by an assert, so the script fails rather than print a stale claim.
"""

import sys
from collections import Counter
from collections.abc import Callable
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "backend" / "src"))

from phenoctx.cohort import HBA1C_LOINC, PRESETS, Judgments, build_cohort  # noqa: E402
from phenoctx.db import DEFAULT_CSV_DIR, connect  # noqa: E402
from phenoctx.emerge import (  # noqa: E402
    CASE_PATHS,
    CODE_SETS,
    CONTROL_CRITERIA,
    UNAVAILABLE,
    UNLISTED_MEDICATIONS,
    EmergeEvidence,
    EmergePatient,
    evaluate_all,
    evaluate_rows,
    rows_by_patient,
)
from phenoctx.tiers import build_tiers  # noqa: E402

OUT = REPO_ROOT / "article_assets" / "part4_results.md"
DIAGNOSIS = "44054006"
KIDNEY = "127013003"
ONE_TIME_INSULIN = "311034"  # Regular insulin. In this data, always a single hospital dose.
PREDIABETES = "714628002"
CODED = Judgments(
    evidence="codes",
    include_diagnosis=True,
    include_complications=True,
    include_other_complications=True,
)


def table(header: list[str], rows: list[list[object]]) -> str:
    lines = [header, ["---"] * len(header), *rows]
    return "\n".join("| " + " | ".join(str(cell) for cell in line) + " |" for line in lines)


def main() -> None:
    con = connect(DEFAULT_CSV_DIR)

    def ids(sql: str, *params: object) -> set[str]:
        return {row[0] for row in con.execute(sql, list(params)).fetchall()}

    patients = {p.id: p for p in evaluate_all(con)}
    rows = rows_by_patient(con, None)
    total = len(patients)
    status = {s: {i for i, p in patients.items() if p.status == s} for s in STATUSES}
    cases, controls = status["case"], status["control"]
    on_path = {
        path["id"]: {i for i, p in patients.items() if p.path == path["id"]} for path in CASE_PATHS
    }
    coded = set(build_cohort(con, CODED).evidence_by_patient)
    high = set(build_cohort(con, PRESETS["hba1c"].judgments).evidence_by_patient)
    plain = ids("SELECT PATIENT FROM conditions WHERE CODE = ?", DIAGNOSIS)

    # --- Counts ---
    path_rows = [[p["id"][-1], p["text"], len(on_path[p["id"]])] for p in CASE_PATHS]
    failed = Counter(f for p in patients.values() for f in p.failed_controls)
    only = Counter(p.failed_controls[0] for p in patients.values() if len(p.failed_controls) == 1)
    control_rows = [[c["id"], c["text"], failed[c["id"]], only[c["id"]]] for c in CONTROL_CRITERIA]

    # --- Overlap ---
    tiers = {t: set() for t in ("confirmed", "probable", "not_a_case")}
    for patient in build_tiers(con).patients:
        tiers[patient.tier].add(patient.id)
    mine = {
        f"Preset: {p.name}": set(build_cohort(con, p.judgments).evidence_by_patient)
        for p in PRESETS.values()
    }
    mine["Coded cohort"] = coded
    mine["Tier: confirmed"] = tiers["confirmed"]
    mine["Tier: probable"] = tiers["probable"]
    mine["Tier: confirmed or probable"] = tiers["confirmed"] | tiers["probable"]
    overlap_rows = [
        [
            name,
            len(group),
            len(group & cases),
            len(group & status["neither"]),
            len(group & controls),
            len(cases - group),
        ]
        for name, group in mine.items()
    ]
    tier_rows = [
        [
            name,
            *(len(tiers[name] & on_path[p["id"]]) for p in CASE_PATHS),
            len(tiers[name] & status["neither"]),
            len(tiers[name] & controls),
        ]
        for name in tiers
    ]
    assert cases <= coded and controls.isdisjoint(coded | high)

    # --- Coded patients who aren't cases ---
    def why(p: EmergePatient) -> str:
        medication, insulin = p.facts.first_type_2_medication, p.facts.first_insulin
        if medication and insulin:
            assert medication == insulin
            return "Both drugs, first prescribed on the same date"
        if insulin:
            assert p.facts.type_2_dates == 1
            return "Insulin only, and type 2 codes on just one date"
        assert not medication and not p.facts.case_abnormal_labs
        return "No listed diabetes drug and no abnormal lab"

    missed = {i: why(patients[i]) for i in coded - cases}
    missed_rows = [
        [
            reason,
            n,
            sum(missed[i] == reason for i in missed.keys() & tiers["confirmed"]),
            sum(missed[i] == reason for i in missed.keys() & plain),
        ]
        for reason, n in Counter(missed.values()).most_common()
    ]

    # --- Alternative readings, by changing the rows the evaluator sees ---
    def variant(change: Callable[[EmergeEvidence], EmergeEvidence | None]) -> dict:
        changed = {i: [n for r in rows.get(i, []) if (n := change(r))] for i in patients}
        return {i: evaluate_rows(i, new) for i, new in changed.items()}

    def cases_in(result: dict[str, EmergePatient]) -> set[str]:
        return {i for i, p in result.items() if p.status == "case"}

    def with_roles(row: EmergeEvidence, roles: list[str]) -> EmergeEvidence:
        return row.model_copy(update={"roles": roles})

    def without_kidney(row: EmergeEvidence) -> EmergeEvidence:
        # It still excludes controls, because their list is all of 250.xx.
        return with_roles(row, ["other_control_diagnosis"]) if row.code == KIDNEY else row

    def above_200(row: EmergeEvidence) -> EmergeEvidence:
        if "random_glucose" in row.roles and float(row.value) == 200:
            return with_roles(row, [r for r in row.roles if r != "case_abnormal_lab"])
        return row

    def all_fasting(row: EmergeEvidence) -> EmergeEvidence:
        if "random_glucose" in row.roles and float(row.value) >= 125:
            return with_roles(row, list({*row.roles, "case_abnormal_lab"}))
        return row

    # Every regular insulin order starts and stops at the same moment, during a hospital admission.
    one_time = ids(
        "SELECT m.PATIENT FROM medications m JOIN encounters e ON e.Id = m.ENCOUNTER "
        "WHERE m.CODE = ? AND m.START = m.STOP AND e.DESCRIPTION LIKE 'Hospital admission%'",
        ONE_TIME_INSULIN,
    )
    assert one_time == ids("SELECT PATIENT FROM medications WHERE CODE = ?", ONE_TIME_INSULIN)
    no_one_time = cases_in(variant(lambda row: None if row.code == ONE_TIME_INSULIN else row))
    (one_time_miss,) = no_one_time - cases
    assert cases <= no_one_time and one_time_miss in tiers["confirmed"]

    no_kidney = cases_in(variant(without_kidney))
    strict_glucose = cases_in(variant(above_200))
    fasting = cases_in(variant(all_fasting))
    no_drugs = cases_in(variant(lambda row: None if row.table == "medications" else row))
    same_day = {
        i
        for i, p in patients.items()
        if p.facts.type_2_dates
        and p.facts.first_insulin
        and p.facts.first_insulin == p.facts.first_type_2_medication
    }
    prose = {
        i
        for i in coded - cases
        if patients[i].facts.first_type_2_medication or patients[i].facts.case_abnormal_labs
    }
    assert not any(
        p.facts.first_insulin
        and p.facts.first_type_2_medication
        and p.facts.first_insulin < p.facts.first_type_2_medication
        for p in patients.values()
        if p.facts.type_2_dates
    )
    assert strict_glucose <= cases and no_kidney <= cases

    def change(result: set[str]) -> str:
        return f"{len(result)} ({len(result - cases):+d}, -{len(cases - result)})"

    variants = [
        ["As implemented", len(cases)],
        ["Random glucose > 200 instead of >= 200", change(strict_glucose)],
        ["Every glucose test treated as fasting (>= 125)", change(fasting)],
        ["Kidney disorder code (no type stated) not counted as type 2", change(no_kidney)],
        ["Single hospital doses of insulin ignored", change(no_one_time)],
        ["A type 2 drug on the same date as insulin counts as before it", change(cases | same_day)],
        [
            "Kho et al.'s sentence read alone: a type 2 code plus an abnormal lab or type 2 drug, "
            "added to the paths",
            change(cases | prose),
        ],
    ]
    kidney_paths = Counter(patients[i].path for i in cases - no_kidney)
    assert set(kidney_paths) == {"path_5"}

    # --- What medications add ---
    drugs = list(
        CODE_SETS["insulin"]["codes"]
        | CODE_SETS["type_2_medication"]["codes"]
        | UNLISTED_MEDICATIONS
    )
    on_drug = ids("SELECT PATIENT FROM medications WHERE list_contains(?, CODE)", drugs)
    unlisted_only = {
        i
        for i in ids(
            "SELECT PATIENT FROM medications WHERE list_contains(?, CODE)",
            list(UNLISTED_MEDICATIONS),
        )
        if not patients[i].facts.first_insulin and not patients[i].facts.first_type_2_medication
    }
    needs_drug = cases - no_drugs
    need_rows = [
        [p["id"][-1], len(on_path[p["id"]]), len(on_path[p["id"]] & needs_drug)] for p in CASE_PATHS
    ]
    gained = no_drugs - cases
    assert on_drug <= coded and not on_path["path_4"] and not unlisted_only

    # --- Path 5: who are they? ---
    for_prediabetes = ids(
        "SELECT PATIENT FROM medications WHERE list_contains(?, CODE) AND REASONCODE = ?",
        list(CODE_SETS["insulin"]["codes"]),
        PREDIABETES,
    )
    max_a1c = dict(
        con.execute(
            "SELECT PATIENT, max(CAST(VALUE AS DOUBLE)) FROM observations "
            "WHERE CODE = ? GROUP BY 1",
            [HBA1C_LOINC],
        ).fetchall()
    )
    profile_rows = []
    for path in CASE_PATHS:
        group = on_path[path["id"]]
        if group:
            profile_rows.append(
                [
                    path["id"][-1],
                    len(group),
                    len(group & plain),
                    len(group & for_prediabetes),
                    len(group & high),
                    sum(max_a1c.get(i, 99) < 4 for i in group),
                ]
            )
    path_5 = on_path["path_5"]
    no_plain = path_5 - plain
    assert no_plain == path_5 & for_prediabetes
    assert all(max_a1c.get(i) for i in path_5)

    # --- Ever vs now ---
    latest = {
        patient: (day, value)
        for patient, day, value in con.execute(
            "SELECT PATIENT, max(DATE), arg_max(CAST(VALUE AS DOUBLE), DATE) FROM observations "
            "WHERE CODE = ? GROUP BY PATIENT",
            [HBA1C_LOINC],
        ).fetchall()
    }
    first_high = dict(
        con.execute(
            "SELECT PATIENT, min(DATE) FROM observations WHERE CODE = ? "
            "AND CAST(VALUE AS DOUBLE) >= 6.5 GROUP BY PATIENT",
            [HBA1C_LOINC],
        ).fetchall()
    )
    dead = ids("SELECT Id FROM patients WHERE DEATHDATE IS NOT NULL")

    def drugs_at_latest(patient: str) -> list[str]:
        return [
            row[0]
            for row in con.execute(
                "SELECT DISTINCT CODE FROM medications WHERE PATIENT = ? "
                "AND list_contains(?, CODE) "
                "AND START <= ? AND (STOP IS NULL OR STOP > ?) ORDER BY CODE",
                [patient, drugs, latest[patient][0], latest[patient][0]],
            ).fetchall()
        ]

    def drug_mix(group: set[str]) -> Counter[str]:
        insulin = CODE_SETS["insulin"]["codes"]
        listed = CODE_SETS["type_2_medication"]["codes"]
        mix: Counter[str] = Counter()
        for patient in group:
            active = drugs_at_latest(patient)
            names = [
                name
                for name, codes in (("metformin", listed), ("insulin", insulin))
                if any(code in codes for code in active)
            ]
            mix[" and ".join(names) or "none"] += 1
        return mix

    now_low = {i for i in high if latest[i][1] < 6.5}
    now_high = high - now_low
    mixes = {"below 6.5": drug_mix(now_low), "6.5 or above": drug_mix(now_high)}
    ever_rows = [
        [
            name,
            len(group),
            len(group & on_drug),
            len(group) - mixes[name]["none"],
            mixes[name]["metformin"],
            mixes[name]["insulin"],
            mixes[name]["metformin and insulin"],
            len(group & dead),
        ]
        for name, group in (("below 6.5", now_low), ("6.5 or above", now_high))
    ]
    assert not mixes["below 6.5"]["none"] and mixes["6.5 or above"]["none"]
    first_drug = dict(
        con.execute(
            "SELECT PATIENT, min(START) FROM medications WHERE list_contains(?, CODE) GROUP BY 1",
            [drugs],
        ).fetchall()
    )
    drug_timing = Counter(
        "before"
        if first_drug[i].date() < first_high[i].date()
        else "same date"
        if first_drug[i].date() == first_high[i].date()
        else "after"
        for i in now_low & on_drug
    )

    assert not drug_timing["before"] and drug_timing.total() == len(now_low)

    # --- Ages, at the last day of the data or at death ---
    end = con.execute("SELECT max(CAST(START AS DATE)) FROM encounters").fetchone()[0]
    under_18 = ids(
        "SELECT Id FROM patients WHERE BIRTHDATE + INTERVAL 18 YEAR > coalesce(DEATHDATE, ?)", end
    )
    adults_only = [[s, len(status[s]), len(status[s] & under_18)] for s in STATUSES]

    glucose = {i for i, p in patients.items() if p.facts.glucose_tests}

    text = f"""# Part 4 results: the published algorithm against my definitions

Generated by `scripts/part4_results.py` from the full CSVs, using the app's own code. The algorithm
is the 2011 eMERGE specification translated in `docs/emerge_mapping.md`. Population: {total}
synthetic patients.

**These numbers describe synthetic patients and one translation of the algorithm.** They don't
measure how accurate either approach is. There's no chart review here, so nobody's true status is
known.

## Cases and controls

| Status | Patients | Share |
| --- | --- | --- |
| Case | {len(cases)} | {100 * len(cases) / total:.1f}% |
| Control | {len(controls)} | {100 * len(controls) / total:.1f}% |
| Neither | {len(status["neither"])} | {100 * len(status["neither"]) / total:.1f}% |

"Neither" isn't "doesn't have diabetes". It means the record doesn't support either label.

{table(["Path", "Rule", "Cases"], path_rows)}

How often each control rule fails, over all {total} patients:

{table(["Rule", "Requirement", "Patients failing it", "Failing only this"], control_rows)}

{only["C2"]} patients miss being controls only because they never had a glucose test.

## Overlap with my definitions

{
        table(
            ["My definition", "Patients", "Also a case", "Neither", "Control", "Cases outside it"],
            overlap_rows,
        )
    }

- **All {len(cases)} cases are in my coded cohort by construction.** The algorithm's type 2 codes
  are the same seven codes, and path 4, the only path without a code, matched nobody. This isn't
  independent agreement.
- **No control is in the coded cohort or has a high HbA1c.** That also follows from the rules.

My tiers against the case paths:

{table(["Tier", "Path 1", "Path 2", "Path 3", "Path 4", "Path 5", "Neither", "Control"], tier_rows)}

### Coded patients the algorithm doesn't call cases

{
        table(
            ["Why", "Patients", "In my confirmed tier", f"With the diagnosis code {DIAGNOSIS}"],
            missed_rows,
        )
    }

## Who path 5 finds

{
        table(
            [
                "Path",
                "Cases",
                f"Diagnosis code {DIAGNOSIS}",
                "Insulin prescribed for prediabetes",
                "Any HbA1c >= 6.5",
                "Highest HbA1c below 4.0",
            ],
            profile_rows,
        )
    }

**{len(no_plain)} of the {len(path_5)} path 5 cases have no type 2 diagnosis code.** They qualify
through complication codes, plus insulin whose recorded reason is prediabetes. For
{profile_rows[-1][5]} of the {len(path_5)}, the highest HbA1c ever recorded is below 4.0%, which is
unusually low. These look like quirks of the synthetic records rather than real care, and they make
up most of the algorithm's largest group of cases.

## What medications add

- **Patients found only through a medication, with no type 2 code: {len(on_path["path_4"])}.** All
  {len(on_drug)} patients on any diabetes drug already have a type 2 code.
- **Cases that need their medication evidence: {len(needs_drug)} of {len(cases)}.** With every
  prescription removed, {len(cases & no_drugs)} would still be cases, through a code and an abnormal
  lab.
- **Non-cases that would become cases without prescriptions: {len(gained)}.** They have a code and
  an abnormal lab, but their insulin takes them out of path 3 and no other path fits.

{table(["Path", "Cases", "Need the medication evidence"], need_rows)}

So here medications don't find new people. They decide which coded patients have enough support.

## Ever vs now

{len(high)} patients have had an HbA1c at or above 6.5%. For {len(now_low)} of them the latest
result is below 6.5%. "At latest test" means the prescription had started and hadn't stopped by
then.

{
        table(
            [
                "Latest HbA1c",
                "Patients",
                "Any diabetes drug ever",
                "On one at latest test",
                "Metformin only",
                "Insulin only",
                "Both",
                "Since died",
            ],
            ever_rows,
        )
    }

- **All {
        len(now_low)
    } were on a diabetes drug at their latest test.** For them, a latest result below
  6.5% is a result on treatment. It isn't a sign that the earlier result was wrong.
- **Of the {len(now_high)} whose latest result is still high, only
  {len(now_high) - mixes["6.5 or above"]["none"]} were on one.** In this data, falling below 6.5%
  goes with being treated.
- The first drug started on the same date as the first high result for {drug_timing["same date"]} of
  the {len(now_low)}, and after it for {drug_timing["after"]}. It never started before.
- This is an association in simulated records. It says nothing about how well the drugs work.

## How much the readings matter

{table(["Reading", "Cases (gained, lost)"], variants)}

- The kidney code is my most debatable mapping. Without it, path 5 loses
  {kidney_paths["path_5"]} cases and the other paths lose none.
- {len(one_time)} patients got regular insulin as a single dose during a hospital admission. The
  published rule counts any insulin order, so I count it too. For one of them, `{
        one_time_miss[:6]
    }`,
  that dose is the only reason they aren't a case.
- All {len(same_day)} patients with a type 2 code whose type 2 drug wasn't strictly first got both
  drugs on the **same date**. None had insulin first.

## What couldn't be evaluated

{
        table(
            ["Criterion", "What's missing", "How it's handled"],
            [[u["criterion"], u["missing"], u["handling"]] for u in UNAVAILABLE],
        )
    }

- **Family history couldn't be checked for any of the {
        len(controls)
    } controls**, so the group may be
  too large.
- **Who entered the diagnosis couldn't be checked for any of the {len(path_5)} path 5 cases.**
- **Glucose was never tested in {total - len(glucose)} of {total} patients**, so they can't be
  controls.
- **Newer drugs:** nobody is only on a drug missing from the 2011 list.
- **Age:** the papers studied adults, but the algorithm has no age rule and I added none. Under 18
  at the end of the data ({end}) or at death:

{table(["Status", "Patients", "Under 18"], adults_only)}
"""
    OUT.write_text(text)
    print(text)


STATUSES = ("case", "control", "neither")

if __name__ == "__main__":
    main()
