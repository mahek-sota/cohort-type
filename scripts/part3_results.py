"""Produce every figure in the part 3 article assets.

Writes article_assets/part3_results.md and article_assets/testing_frequency_caveat.md. Run:

    cd backend && uv run python ../scripts/part3_results.py

Counts come from the app's own code (`build_cohort`, `build_tiers`), so they are the numbers the
explorer shows. part3_results.md is identical on the full CSVs and the committed extract. The
testing caveat needs birth and death dates, which the extract leaves out, so it is written only
from the full CSVs.
"""

import statistics
import sys
from collections import Counter
from datetime import date
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "backend" / "src"))

from phenoctx.cohort import HBA1C_LOINC, PRESETS, Judgments, build_cohort  # noqa: E402
from phenoctx.db import REPO_ROOT as DATA_ROOT  # noqa: E402
from phenoctx.db import connect  # noqa: E402
from phenoctx.tiers import CASE_TIERS, build_tiers  # noqa: E402

ASSETS = REPO_ROOT / "article_assets"
DROP_COLUMNS = [
    "Patient",
    "HbA1c tests",
    "Qualifying date (value)",
    "Later results below 6.5",
    "Most recent",
    "Reason",
    "Tier",
    'Still in under "Either" + confirmation',
]
DROP_HEADER = "| " + " | ".join(DROP_COLUMNS) + " |\n" + "|---" * len(DROP_COLUMNS) + "|"
THRESHOLD = 6.5
# Synthea's export window: referenceTime 2026-09-18 with exporter.years_of_history = 10, from
# data/synthea/generation_metadata.json.
WINDOW_END = date(2026, 9, 18)
WINDOW_START = date(2016, 9, 18)


def with_confirmation(judgments: Judgments, window: int | None = None) -> Judgments:
    return judgments.model_copy(
        update={"hba1c_confirmation": "two_dates", "confirmation_window_days": window}
    )


def count(con, judgments: Judgments) -> int:
    return build_cohort(con, judgments).count


def quartiles(values: list[float]) -> tuple[float, float, float]:
    q1, q2, q3 = statistics.quantiles(values, n=4, method="inclusive")
    return q1, q2, q3


def main() -> None:
    assert (DATA_ROOT / "data").is_dir()
    con = connect()
    q = lambda sql, *p: con.execute(sql, list(p)).fetchall()  # noqa: E731
    con.execute(
        "CREATE TEMP TABLE a1c AS SELECT PATIENT AS patient, DATE AS ts, CAST(DATE AS DATE) AS day,"
        " TRY_CAST(VALUE AS DOUBLE) AS value FROM observations WHERE CODE = ?",
        [HBA1C_LOINC],
    )

    labs = PRESETS["hba1c"].judgments
    either = PRESETS["text-or-hba1c"].judgments

    # --- 1. Confirmation off vs on ---
    rows_main = [
        (PRESETS["hba1c"].name, count(con, labs), count(con, with_confirmation(labs))),
        (PRESETS["text-or-hba1c"].name, count(con, either), count(con, with_confirmation(either))),
    ]
    windows = [None, 90, 180, 365, 371, 730]
    window_counts = [(w, count(con, with_confirmation(labs, w))) for w in windows]

    # --- 2. Tiers ---
    tiers = build_tiers(con)
    by_id = {p.id: p for p in tiers.patients}
    rule_text = {r["id"]: r["text"] for t in CASE_TIERS["tiers"] for r in t["rules"]}

    # --- 3. Who drops out under confirmation, and why ---
    unconfirmed = set(build_cohort(con, labs).evidence_by_patient)
    confirmed = set(build_cohort(con, with_confirmation(labs)).evidence_by_patient)
    either_kept = set(build_cohort(con, with_confirmation(either)).evidence_by_patient)
    dropped = sorted(unconfirmed - confirmed)
    drop_rows = []
    reasons: Counter[str] = Counter()
    for patient in dropped:
        tests, high_day, high_value, later_low, last_value = q(
            """
            WITH first_high AS (SELECT min(day) AS d FROM a1c WHERE patient = ? AND value >= ?)
            SELECT count(*),
                   (SELECT d FROM first_high),
                   max(value) FILTER (day = (SELECT d FROM first_high)),
                   count(*) FILTER (day > (SELECT d FROM first_high) AND value < ?),
                   arg_max(value, ts)
            FROM a1c WHERE patient = ?
            """,
            patient,
            THRESHOLD,
            THRESHOLD,
            patient,
        )[0]
        reason = (
            "only one HbA1c ever"
            if tests == 1
            else "a later result below 6.5"
            if later_low
            else "other results, none later and below 6.5"
        )
        reasons[reason] += 1
        tier = by_id[patient]
        drop_rows.append(
            f"| `{patient[:6]}` | {tests} | {high_day} ({high_value:g}%) | {later_low} "
            f"| {last_value:g}% | {reason} | {tier.tier} ({', '.join(tier.rules)}) "
            f"| {'yes' if patient in either_kept else 'no'} |"
        )

    # --- 4. The probable tier ---
    probable = [p.id for p in tiers.patients if p.tier == "probable"]
    prob_max = dict(q("SELECT patient, max(value) FROM a1c GROUP BY patient"))
    never_tested = [p for p in probable if p not in prob_max]
    tested = [prob_max[p] for p in probable if p in prob_max]
    prob_buckets = Counter(
        "below 5.7 (normal)" if v < 5.7 else "5.7 to 6.4 (prediabetes range)" for v in tested
    )
    assert all(v < THRESHOLD for v in tested)

    tier_rows = "\n".join(
        f"| {s.label} | {s.count} | {100 * s.count / tiers.population:.1f}% | "
        + "; ".join(f"{rule_text[r]}: {n}" for r, n in s.rule_counts.items())
        + " |"
        for s in tiers.tiers
    )
    lost_either = rows_main[1][1] - rows_main[1][2]

    results = (
        f"""# Part 3 results: confirmation and case tiers

Generated by `scripts/part3_results.py` from the app's own code. A qualifying HbA1c is at or above
{THRESHOLD}%. "Confirmed" means qualifying results on two different calendar dates. Population:
{tiers.population} synthetic patients.

## Confirmation off vs on

| Definition | Confirmation off | Confirmation on | Change |
|---|---|---|---|
"""
        + "\n".join(f"| {name} | {off} | {on} | {on - off:+d} |" for name, off, on in rows_main)
        + f"""

Under the combined text-or-HbA1c definition, confirmation applies to the lab source only, so a
type 2 complication code still qualifies a patient alone. That is why it loses {lost_either}
patients rather than {len(dropped)}.

Sensitivity to a window (two qualifying dates at most N days apart), lab-only definition:

| Window | Patients |
|---|---|
"""
        + "\n".join(
            f"| {'any time apart' if w is None else f'{w} days'} | {n} |" for w, n in window_counts
        )
        + f"""

The jump between 365 and 371 days is Synthea's 7-day time step: an annual visit lands 53 weeks
(371 days) after the previous one. See `confirmation_check.md`.

## Case tiers

| Tier | Patients | Share | Rules matched (a patient can match more than one) |
|---|---|---|---|
{tier_rows}

## Why patients dropped out under confirmation

{len(dropped)} of the {len(unconfirmed)} lab-qualified patients have qualifying results on one date
only:

| Reason | Patients |
|---|---|
"""
        + "\n".join(f"| {k} | {v} |" for k, v in sorted(reasons.items()))
        + f"""

{DROP_HEADER}
"""
        + "\n".join(drop_rows)
        + f"""

All {len(dropped)} have a diabetes code, so every one stays **confirmed** through "code and a
qualifying HbA1c". In this data, confirmation changes the lab-only count but moves no patient
between tiers.

## Inside the probable tier

All {len(probable)} probable patients have a diabetes code and no HbA1c at or above {THRESHOLD}%.
No patient is probable through "one qualifying date, no code".

| Highest HbA1c on record | Patients |
|---|---|
| never tested | {len(never_tested)} |
"""
        + "\n".join(f"| {k} | {v} |" for k, v in sorted(prob_buckets.items()))
        + "\n"
    )

    (ASSETS / "part3_results.md").write_text(results)
    print(results)

    # --- Testing frequency caveat ---
    patient_columns = {row[0] for row in q("DESCRIBE patients")}
    if not {"BIRTHDATE", "DEATHDATE"} <= patient_columns:
        print(
            "Skipped testing_frequency_caveat.md: it needs birth and death dates, which only the "
            "full CSVs have. See data/README.md."
        )
        return

    # Tests per person-year inside the export window, for patients with a diabetes code, counting
    # only the time each patient was alive within the window. Patients observed for under a year
    # are left out, since one test would read as a high yearly rate.
    coded = [p.id for p in tiers.patients if p.has_code]
    rates_rows = q(
        """
        WITH spans AS (
            SELECT Id AS patient,
                   greatest(?::DATE, BIRTHDATE) AS s,
                   least(?::DATE, coalesce(DEATHDATE, ?::DATE)) AS e
            FROM patients WHERE list_contains(?, Id)
        )
        SELECT patient, (e - s) / 365.25 AS years,
               (SELECT count(*) FROM a1c
                 WHERE a1c.patient = spans.patient AND day >= spans.s AND day < spans.e) AS tests
        FROM spans WHERE e - s >= 365
        """,
        WINDOW_START,
        WINDOW_END,
        WINDOW_END,
        coded,
    )
    rates_all = sorted(tests / years for _, years, tests in rates_rows)
    rates_tested = [r for r in rates_all if r > 0]
    a_q = quartiles(rates_all)
    t_q = quartiles(rates_tested)

    gaps = q(
        "SELECT gap FROM (SELECT day - lag(day) OVER (PARTITION BY patient ORDER BY ts) AS gap "
        "FROM a1c WHERE day >= ?) WHERE gap > 0",
        WINDOW_START,
    )
    gaps = [g for (g,) in gaps]
    under_90 = sum(g < 90 for g in gaps)
    weekly = sum(g == 7 for g in gaps)
    ever_tested = q("SELECT count(DISTINCT patient) FROM a1c")[0][0]
    heavy = q(
        "SELECT count(*) FROM (SELECT patient FROM a1c GROUP BY patient HAVING count(*) >= 50)"
    )[0][0]

    caveat = f"""# Caveat: how often Synthea patients get HbA1c tests

**This is a caveat about the synthetic data, not a finding about real patients.** It compares one
property of Synthea's output with one published real-world study, to show where the simulation can
and can't stand in for real records. Generated by `scripts/part3_results.py`.

## Synthea (this dataset)

Patients with a diabetes diagnosis or complication code, observed for at least a year within the
10-year export window ({WINDOW_START} to {WINDOW_END}): {len(rates_all)} patients.

| | Median | IQR |
|---|---|---|
| HbA1c tests per year, all {len(rates_all)} | {a_q[1]:.1f} | {a_q[0]:.1f}–{a_q[2]:.1f} |
| HbA1c tests per year, the {len(rates_tested)} tested at least once | {t_q[1]:.1f} \
| {t_q[0]:.1f}–{t_q[2]:.1f} |

Across everyone with an HbA1c in the window, {under_90} of {len(gaps)} gaps between consecutive test
dates ({100 * under_90 / len(gaps):.0f}%) are shorter than 90 days, and {weekly}
({100 * weekly / len(gaps):.0f}%) are exactly 7 days. Over the whole record, {ever_tested} of
{tiers.population} patients ({100 * ever_tested / tiers.population:.0f}%) have at least one HbA1c,
and {heavy} have 50 or more.

## A real-world comparison

Imai et al. (2021) studied 6,424 people with type 2 diabetes in about 254 Australian general
practices, July 2013 to June 2018. The median was **1.6 HbA1c tests per patient per year** (IQR
1.2–2.2). The median adherence to guideline intervals (3 or 6 months, depending on control) was
50%. The authors note this median is below the recommended "at least 2 tests yearly".

## What the comparison suggests, and what it doesn't

- **The typical yearly volume is similar, but the spread isn't.** Synthea's median for tested
  coded patients is {t_q[1]:.1f} tests a year against 1.6 in the study. Synthea's upper quartile is
  {t_q[2]:.1f} against 2.2, so its most-tested quarter gets about {t_q[2] / 2.2:.0f} times as many
  tests.
- **The timing is not.** HbA1c reflects about three months of glucose, and guidelines space tests 3
  to 6 months apart. Synthea packs many tests a week apart and others exactly 53 weeks apart, an
  artefact of its 7-day time step and annual visits. Real records have irregular gaps driven by
  appointments, missed visits, and changes in care.
- **For the confirmation rule, timing matters more than volume.** The median gap between the first
  two qualifying results is 371 days, so any window under a year mostly measures the simulator's
  schedule. The ADA asks for a confirmatory test to be done without delay, not at the next
  annual visit. A diagnosis can also rest on a same-day pair of different tests (HbA1c plus
  glucose), which this project doesn't model.
- **One study isn't "real-world data" in general.** It covers one Australian region's general
  practices, and testing differs by country, insurer, and patient. Treat the comparison as a sanity
  check on one dimension, not a benchmark.

## Sources

- Imai C, Li L, Hardie R-A, Georgiou A. *Adherence to guideline-recommended HbA1c testing frequency
  and better outcomes in patients with type 2 diabetes: a 5-year retrospective cohort study in
  Australian general practice.* BMJ Quality & Safety 2021;30(9):706–714.
  doi:10.1136/bmjqs-2020-012026. <https://pmc.ncbi.nlm.nih.gov/articles/PMC8380884>
- American Diabetes Association, Standards of Care, section 2 (diagnosis). Without unequivocal
  hyperglycaemia, diagnosis needs two abnormal results, either from the same sample or from two
  different time points, with the second test done without delay. Read from secondary summaries,
  not the current Standards text, so check that before quoting: <https://pmc.ncbi.nlm.nih.gov/articles/PMC10725812>
"""
    (ASSETS / "testing_frequency_caveat.md").write_text(caveat)
    print(caveat)


if __name__ == "__main__":
    main()
