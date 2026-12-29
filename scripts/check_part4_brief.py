"""Check every number in article_assets/part4_article_brief.md. Changes nothing.

    cd backend && uv run python ../scripts/check_part4_brief.py

Each claim below pairs wording from the brief with the exact text that supports it, in a generated
file, a documented source, or the app's own results. It fails if:

- the wording is no longer in the brief, or its support is no longer in the source
- the wording has a number that its support doesn't
- any other number is left in the brief that isn't listed in NOT_RESULTS
"""

import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "backend" / "src"))

from phenoctx.db import connect  # noqa: E402
from phenoctx.emerge import (  # noqa: E402
    evaluate_all,
    evaluate_rows,
    rows_by_patient,
)

ASSETS = REPO_ROOT / "article_assets"
RESULTS = "part4_results.md"
DATA = "emerge_data_check.md"
PUBLISHED = "docs/emerge_t2dm.md"

CASES = "| Case | 115 |"
CONTROLS = "| Control | 58 |"
NEITHER = "| Neither | 980 |"
CODED = "| Coded cohort | 169 | 115 | 54 | 0 | 0 |"
CONFIRMED = "| Tier: confirmed | 41 | 40 | 1 | 0 |"
PROBABLE = "| Tier: probable | 128 | 75 | 53 | 0 |"
TYPE_2_TEXT = '| Preset: Mentions "type 2 diabetes" | 115 | 79 |'
PATHS = [
    "| 1 | Type 2 code, and a type 2 medication started before insulin | 5 |",
    "| 2 | Type 2 code and a type 2 medication, no insulin | 33 |",
    "| 3 | Type 2 code and an abnormal lab, no diabetes medication | 19 |",
    "| 4 | Type 2 medication and an abnormal lab, no type 2 code | 0 |",
    "| 5 | Type 2 codes on two or more dates and insulin, no type 2 medication | 58 |",
]
NO_PLAIN_CODE = "51 of the 58 path 5 cases have no type 2 diagnosis code."
LOW_HBA1C = "33 of the 58, the highest HbA1c ever recorded is below 4.0%"
ON_DRUG_COUNT = "116 patients on any diabetes drug already have a type 2 code."
NEED_DRUGS = "Cases that need their medication evidence: 75 of 115."
EVER = (
    "41 patients have had an HbA1c at or above 6.5%. "
    "For 18 of them the latest result is below 6.5%."
)
ALL_18 = "All 18 were on a diabetes drug at their latest test."
STILL_HIGH = "Of the 23 whose latest result is still high, only 3 were on one."
NO_GLUCOSE = "620 patients miss being controls only because they never had a glucose test."
KIDNEY = "| Kidney disorder code (no type stated) not counted as type 2 | 97 (+0, -18) |"
SAME_DATE = "| Both drugs, first prescribed on the same date | 9 |"
POPULATION = "Population: 1153 synthetic patients."
CASE_REVIEW = ["Northwestern | 56 of 57 | 43 of 43", "Vanderbilt | 50 of 50 | 50 of 50",
               "Marshfield | 99 of 100 | 49 of 50"]  # fmt: skip

# Wording in the brief, the source that supports it, and the text to find there.
CLAIMS: list[tuple[str, str, list[str]]] = [
    # The story
    ("same 1,153 synthetic patients", RESULTS, [POPULATION]),
    ("The published algorithm says 115.", RESULTS, [CASES]),
    ("It also finds 58 controls and leaves 980 as neither.", RESULTS, [CONTROLS, NEITHER]),
    (
        "All 115 cases are in my coded cohort of 169, and it leaves out the other 54.",
        RESULTS,
        ["All 115 cases are in my coded cohort", CODED],
    ),
    (
        "It keeps 40 of my 41 confirmed patients but only 75 of my 128 probable ones.",
        RESULTS,
        [CONFIRMED, PROBABLE],
    ),
    (
        "Path 5 has 58 of the 115 cases, and 51 of those have no type 2 diagnosis code.",
        RESULTS,
        [PATHS[4], CASES, NO_PLAIN_CODE],
    ),
    ("For 33 of the 58, HbA1c never reached 4.0%.", RESULTS, [LOW_HBA1C]),
    (
        "All 116 patients on a diabetes drug already had a type 2 code.",
        RESULTS,
        [ON_DRUG_COUNT],
    ),
    (
        "Remove every prescription and 75 of the 115 cases disappear.",
        RESULTS,
        [NEED_DRUGS],
    ),
    (
        "18 patients once had an HbA1c at or above 6.5% but are below it on their latest test.",
        RESULTS,
        [EVER],
    ),
    ("All 18 were on a diabetes drug at that test.", RESULTS, [ALL_18]),
    ("Of the 23 still high, only 3 were.", RESULTS, [STILL_HIGH]),
    (
        "`a0f6ff` has a type 2 diagnosis code and 13 HbA1c results at or above 6.5%, and is "
        "confirmed in my tiers. The algorithm says neither, because of one dose of insulin "
        "given during a hospital procedure in 2024.",
        "app",
        [
            "a0f6ff is neither: codes 44054006, 13 HbA1c results >= 6.5%, insulin from 2024",
            "a0f6ff without medications is path_3",
        ],
    ),
    (
        "Without that dose, they would be a case.",
        RESULTS,
        ["For one of them, `a0f6ff`, that dose is the only reason they aren't a case."],
    ),
    # Key numbers
    (
        "| Cases if single hospital doses of insulin are ignored | 116 (1 more) |",
        RESULTS,
        ["| Single hospital doses of insulin ignored | 116 (+1, -0) |"],
    ),
    ("| Population | 1,153 synthetic patients |", RESULTS, [POPULATION]),
    ("| Case / control / neither | 115 / 58 / 980 |", RESULTS, [CASES, CONTROLS, NEITHER]),
    ("| Paths 1 / 2 / 3 / 4 / 5 | 5 / 33 / 19 / 0 / 58 |", RESULTS, PATHS),
    ("| Coded cohort: cases / neither | 115 / 54 of 169 |", RESULTS, [CODED]),
    ("| Confirmed tier: cases / neither | 40 / 1 of 41 |", RESULTS, [CONFIRMED]),
    ("| Probable tier: cases / neither | 75 / 53 of 128 |", RESULTS, [PROBABLE]),
    (
        "| Exact SNOMED code preset: patients / cases | 74 / 64 |",
        RESULTS,
        ["| Preset: Exact SNOMED code | 74 | 64 |"],
    ),
    (
        '| "Type 2 diabetes" text preset: patients / cases | 115 / 79 |',
        RESULTS,
        [TYPE_2_TEXT],
    ),
    (
        '| "Diabet" text preset: patients / cases | 474 / 115 |',
        RESULTS,
        ['| Preset: Mentions "diabet" | 474 | 115 |'],
    ),
    (
        "| HbA1c preset: patients / cases | 41 / 40 |",
        RESULTS,
        ["| Preset: Any HbA1c at or above 6.5 | 41 | 40 |"],
    ),
    (
        "| Text-or-HbA1c preset: patients / cases | 142 / 105 |",
        RESULTS,
        ['| Preset: Mentions "type 2 diabetes" or high HbA1c | 142 | 105 |'],
    ),
    (
        "| Left out: no listed drug and no abnormal lab | 34 |",
        RESULTS,
        ["| No listed diabetes drug and no abnormal lab | 34 |"],
    ),
    (
        "| Left out: insulin only, codes on one date | 11 |",
        RESULTS,
        ["| Insulin only, and type 2 codes on just one date | 11 |"],
    ),
    (
        "| Left out: both drugs first prescribed on the same date | 9 |",
        RESULTS,
        [SAME_DATE],
    ),
    (
        "| Not a control only because glucose was never tested | 620 |",
        RESULTS,
        [NO_GLUCOSE],
    ),
    ("| Path 5 cases with no type 2 diagnosis code | 51 of 58 |", RESULTS, [NO_PLAIN_CODE]),
    (
        "| Path 5 cases whose highest HbA1c is below 4.0% | 33 of 58 |",
        RESULTS,
        [LOW_HBA1C, PATHS[4]],
    ),
    ("| Cases that need their medication evidence | 75 of 115 |", RESULTS, [NEED_DRUGS]),
    (
        "| Latest HbA1c back below 6.5%: on a drug at that test | 18 of 18 |",
        RESULTS,
        [EVER, ALL_18],
    ),
    (
        "| Latest HbA1c still high: on a drug at that test | 3 of 23 |",
        RESULTS,
        [STILL_HIGH],
    ),
    (
        "| Cases if the kidney code isn't counted as type 2 | 97 (18 fewer) |",
        RESULTS,
        [KIDNEY],
    ),
    (
        '| Cases if a same-date drug counts as "before" insulin | 124 (9 more) |',
        RESULTS,
        ["| A type 2 drug on the same date as insulin counts as before it | 124 (+9, -0) |"],
    ),
    (
        "| Cases with glucose > 200 instead of >= 200 | 115 (no change) |",
        RESULTS,
        ["| Random glucose > 200 instead of >= 200 | 115 (+0, -0) |"],
    ),
    (
        "| Patients on insulin prescribed for prediabetes | 61 of 81 on premixed insulin |",
        DATA,
        ["Prediabetes (finding) | 3,125 | 61 |", "Suspension [Humulin] | 4,578 | 81 |"],
    ),
    (
        "| Glucose meter / any diabetes drug | 440 / 116 patients |",
        DATA,
        [
            "Blood glucose meter (physical object) | 440 |",
            "116 patients have at least one.",
        ],
    ),
    (
        "cases confirmed at three sites | 56 of 57, 50 of 50, 99 of 100 |",
        PUBLISHED,
        CASE_REVIEW,
    ),
    ("controls confirmed | 43 of 43, 50 of 50, 49 of 50 |", PUBLISHED, CASE_REVIEW),
    ("both count 115 patients, but share only 79.", RESULTS, [TYPE_2_TEXT, CASES]),
    (
        "58 is both the number of controls and the number of path 5 cases.",
        RESULTS,
        [CONTROLS, PATHS[4]],
    ),
    # Sourcing
    ("2012;19(2):212–218.", PUBLISHED, ["Kho et al. 2012, JAMIA 19(2):212–218"]),
    (
        "2011:1062–1069.",
        PUBLISHED,
        ["Pacheco et al. 2011, AMIA Annu Symp Proc 1062–1069"],
    ),
    ("19 August 2011", PUBLISHED, ["19 August 2011"]),
    ("A different 2025 version exists there.", PUBLISHED, ["2025 algorithm on PheKB"]),
    # Framing and claims to avoid
    ("Without it there are 97 cases.", RESULTS, [KIDNEY]),
    (
        "couldn't be checked for any of the 58 controls.",
        RESULTS,
        ["Family history couldn't be checked for any of the 58 controls"],
    ),
    (
        "For 620 of them, the only thing missing is a glucose test.",
        RESULTS,
        [NO_GLUCOSE],
    ),
    (
        "18 of 18 against 3 of 23 is an association.",
        RESULTS,
        [ALL_18, STILL_HIGH, "This is an association in simulated records."],
    ),
    ("They added no new people, but 75 cases rest on them.", RESULTS, [NEED_DRUGS]),
    (
        'the 9 left-out patients with both drugs took insulin "first". '
        "The two drugs started on the same date.",
        RESULTS,
        [SAME_DATE, "None had insulin first."],
    ),
    # Screenshots
    ("the 115 / 58 / 980 cards", RESULTS, [CASES, CONTROLS, NEITHER]),
    (
        "Select Path 5, then patient `4f2248`: three complication codes, insulin, and no "
        "diagnosis code.",
        "app",
        [
            "4f2248 is path_5: codes 127013003 157141000119108 90781000119102, "
            "insulin for prediabetes"
        ],
    ),
    (
        "Select Path 1, then patient `539bfb`: metformin in 2018, insulin in 2020.",
        "app",
        ["539bfb is path_1: metformin from 2018, insulin from 2020"],
    ),
    (
        "Select Neither, then C4, then patient `a0f6ff`.",
        "app",
        ["a0f6ff fails C3 C4 C5"],
    ),
    (
        "Select Neither, then C2, and open any patient with 0 records.",
        "app",
        ["patients failing only C2 have 0 records"],
    ),
]

# Numbers that aren't results: labels, code systems, links, file names and rule wording.
NOT_RESULTS = [
    r"https?://\S+",
    r"`[^`]*\.(?:md|py)`",
    r"\*\([^)]*\)\*",
    r"\b(?:part4_results|emerge_data_check|docs/emerge_t2dm)\.md",
    r"brief: part 4",
    r"Parts 1 to 3",
    r"\bPart 4\b",
    r"`article_assets/part4_screens/`",
    r"[Tt]ype [12]\b",
    r"\bICD-9\b",
    r"\bHbA1c\b",
    r"(?m)^\d\. ",
    r"\b[Pp]ath \d",
    r"below 4\.0% is unusually low",  # listed in the brief as unsourced
    r"I used the 2011 one",
    r"`a0f6ff`",
    r"the 2024 insulin was a single dose",
]
# Numbers a claim may use without support, because they're part of a rule or a label.
LABELS = [
    r"[Tt]ype [12]\b",
    r"\bHbA1c\b",
    r"\b[Pp]ath \d",
    r"Paths 1 / 2 / 3 / 4 / 5",
    r"`\w{6}`",
    r"\bC[1-6]\b",
    r"6\.5%",
]
NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


def flat(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("**", ""))


def strip(patterns: list[str], text: str) -> str:
    for pattern in patterns:
        text = re.sub(pattern, " ", text)
    return text


def numbers(text: str) -> set[str]:
    return {n.replace(",", "").rstrip(".") for n in NUMBER.findall(text)}


def app_facts() -> str:
    """Return one line per fact the brief takes from the app rather than from a file."""
    con = connect()
    results = {p.id[:6]: p for p in evaluate_all(con)}

    def codes(patient: str) -> str:
        found = {e.code for e in results[patient].evidence if "type_2_diagnosis" in e.roles}
        return " ".join(sorted(found))

    missed, late, ordered = results["a0f6ff"], results["4f2248"], results["539bfb"]
    high = sum({"hba1c", "case_abnormal_lab"} <= set(e.roles) for e in missed.evidence)
    rows = rows_by_patient(con, missed.id)[missed.id]
    without = evaluate_rows(missed.id, [r for r in rows if r.table != "medications"])
    reasons = con.execute(
        "SELECT DISTINCT REASONDESCRIPTION FROM medications WHERE PATIENT = ? "
        "AND DESCRIPTION ILIKE '%insulin%'",
        [late.id],
    ).fetchall()
    insulin_for = "prediabetes" if reasons == [("Prediabetes (finding)",)] else str(reasons)
    only_glucose = {len(p.evidence) for p in results.values() if p.failed_controls == ["C2"]}
    return "\n".join(
        [
            f"a0f6ff is {missed.status}: codes {codes('a0f6ff')}, {high} HbA1c results >= 6.5%, "
            f"insulin from {missed.facts.first_insulin[:4]}",
            f"a0f6ff without medications is {without.path}",
            f"a0f6ff fails {' '.join(missed.failed_controls)}",
            f"4f2248 is {late.path}: codes {codes('4f2248')}, insulin for {insulin_for}",
            f"539bfb is {ordered.path}: "
            f"metformin from {ordered.facts.first_type_2_medication[:4]}, "
            f"insulin from {ordered.facts.first_insulin[:4]}",
            f"patients failing only C2 have {' '.join(map(str, only_glucose))} records",
        ]
    )


def main() -> None:
    raw = (ASSETS / "part4_article_brief.md").read_text()
    raw = re.sub(r"```.*?```", "", raw, flags=re.S)
    brief = flat(raw)
    # List numbers only count as labels at the start of a line, so drop them before flattening.
    rest = flat(re.sub(r"(?m)^\d\. ", "", raw))
    sources = {
        RESULTS: flat((ASSETS / RESULTS).read_text()),
        DATA: flat((ASSETS / DATA).read_text()),
        PUBLISHED: flat((REPO_ROOT / PUBLISHED).read_text()),
        "app": flat(app_facts()),
    }

    problems = []
    for wording, source, support in CLAIMS:
        if flat(wording) not in brief:
            problems.append(f"Not in the brief: {wording}")
        problems += [f"Not in {source}: {text}" for text in support if text not in sources[source]]
        unsupported = numbers(strip(LABELS, wording)) - numbers(" ".join(support))
        if unsupported:
            problems.append(f"No support for {sorted(unsupported)}: {wording}")
    # Longest first, so a short claim can't break up a longer one that contains it.
    for wording, _, _ in sorted(CLAIMS, key=lambda claim: -len(claim[0])):
        rest = rest.replace(flat(wording), " ")
    for match in NUMBER.finditer(strip(NOT_RESULTS, rest)):
        context = strip(NOT_RESULTS, rest)[max(0, match.start() - 50) : match.end() + 30]
        problems.append(f"Unchecked number {match.group()}: ...{context}...")

    if problems:
        sys.exit("\n".join(problems))
    print(f"OK: {len(CLAIMS)} claims checked, and no unchecked numbers.")


if __name__ == "__main__":
    main()
