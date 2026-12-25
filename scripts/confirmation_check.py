"""Check what a confirmation rule would do to the HbA1c cohort, before building it.

Writes article_assets/confirmation_check.md. Run from the repo root:

    cd backend && uv run python ../scripts/confirmation_check.py

Uses the full CSVs when present, otherwise the committed extract. Both hold every HbA1c row, so
the output is identical.

Definitions used throughout:
- An HbA1c row is LOINC 4548-4. A result "qualifies" when TRY_CAST(VALUE AS DOUBLE) >= 6.5, the
  same test the app's lab cohort uses.
- A "date" is the calendar date of the observation timestamp. Two results on the same day count
  as one date.
"""

import statistics
import sys
from collections import Counter
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "backend" / "src"))

from phenoctx.cohort import HBA1C_LOINC  # noqa: E402
from phenoctx.db import connect  # noqa: E402

THRESHOLD = 6.5
OUT = REPO_ROOT / "article_assets" / "confirmation_check.md"


def main() -> None:
    con = connect()
    con.execute(
        """
        CREATE TEMP TABLE a1c AS
        SELECT PATIENT AS patient, DATE AS ts, CAST(DATE AS DATE) AS day,
               TRY_CAST(VALUE AS DOUBLE) AS value, source_line
        FROM observations WHERE CODE = ?
        """,
        [HBA1C_LOINC],
    )
    q = lambda sql, *p: con.execute(sql, list(p)).fetchall()  # noqa: E731

    population = q("SELECT count(*) FROM patients")[0][0]
    rows, non_numeric = q("SELECT count(*), count(*) - count(value) FROM a1c")[0]
    tests = [n for (n,) in q("SELECT count(*) FROM a1c GROUP BY patient ORDER BY 1")]
    days = [n for (n,) in q("SELECT count(DISTINCT day) FROM a1c GROUP BY patient ORDER BY 1")]
    first_year, last_year = q("SELECT year(min(ts)), year(max(ts)) FROM a1c")[0]

    # One row per patient with any qualifying result.
    per_patient = q(
        """
        WITH qual AS (SELECT * FROM a1c WHERE value >= ?),
        q_days AS (SELECT patient, day FROM qual GROUP BY ALL),
        ranked AS (
            SELECT patient, day, row_number() OVER (PARTITION BY patient ORDER BY day) AS n
            FROM q_days
        )
        SELECT
            p.patient,
            (SELECT count(*) FROM a1c WHERE patient = p.patient) AS n_tests,
            (SELECT count(*) FROM q_days WHERE patient = p.patient) AS n_qual_days,
            (SELECT count(*) FROM qual WHERE patient = p.patient) AS n_qual_rows,
            (SELECT max(day) - min(day) FROM ranked
               WHERE patient = p.patient AND n <= 2 HAVING count(*) = 2) AS gap_days,
            (SELECT count(*) FROM a1c
               WHERE patient = p.patient AND value < ?
                 AND day > (SELECT min(day) FROM q_days WHERE patient = p.patient)) AS n_later_low,
            (SELECT value FROM a1c WHERE patient = p.patient
               ORDER BY ts DESC, source_line DESC LIMIT 1) AS last_value
        FROM (SELECT DISTINCT patient FROM qual) p
        ORDER BY p.patient
        """,
        THRESHOLD,
        THRESHOLD,
    )
    high = len(per_patient)
    confirmed = [r for r in per_patient if r[2] >= 2]
    single_qual_day = [r for r in per_patient if r[2] == 1]
    only_one_test = [r for r in per_patient if r[1] == 1]
    later_low = [r for r in per_patient if r[5] > 0]
    last_low = [r for r in per_patient if r[6] < THRESHOLD]
    same_day_qual = [r for r in per_patient if r[3] > r[2]]
    gaps = sorted(r[4] for r in confirmed)

    # Same-date repeats across all HbA1c rows, not just qualifying ones.
    same_day_any = q(
        "SELECT count(*), count(DISTINCT patient) FROM "
        "(SELECT patient, day FROM a1c GROUP BY ALL HAVING count(*) > 1)"
    )[0]
    same_day_disagree = q(
        f"SELECT count(*) FROM (SELECT patient, day FROM a1c GROUP BY ALL "
        f"HAVING min(value) < {THRESHOLD} AND max(value) >= {THRESHOLD})"
    )[0][0]

    # Gaps between consecutive HbA1c dates. Synthea advances in 7-day steps
    # (generate.timestep = 604800000 ms), so most gaps are whole weeks.
    gap_total, gap_weeks = q(
        "SELECT count(*), count(*) FILTER (gap % 7 = 0) FROM "
        "(SELECT day - lag(day) OVER (PARTITION BY patient ORDER BY ts) AS gap FROM a1c) "
        "WHERE gap > 0"
    )[0]
    differing = q(
        "SELECT count(*) FROM (SELECT patient FROM a1c GROUP BY patient "
        "HAVING count(*) <> count(DISTINCT day))"
    )[0][0]

    # Patients with one qualifying date: what does the rest of their record show?
    single_breakdown = Counter(
        "only one HbA1c ever"
        if r[1] == 1
        else "a later result below 6.5"
        if r[5] > 0
        else "other results, none later and below 6.5"
        for r in single_qual_day
    )

    def dist(values: list[int]) -> str:
        qs = statistics.quantiles(values, n=4, method="inclusive")
        return (
            f"min {min(values)}, 25th pct {qs[0]:g}, median {statistics.median(values):g}, "
            f"75th pct {qs[2]:g}, max {max(values)}, mean {statistics.mean(values):.1f}"
        )

    buckets = [(1, 1), (2, 4), (5, 9), (10, 19), (20, 29), (30, 49), (50, 10_000)]
    bucket_rows = "\n".join(
        f"| {lo if lo == hi else f'{lo}+' if hi == 10_000 else f'{lo}–{hi}'} "
        f"| {sum(lo <= t <= hi for t in tests)} |"
        for lo, hi in buckets
    )

    md = (
        f"""# Confirmation check: HbA1c (LOINC {HBA1C_LOINC})

Generated by `scripts/confirmation_check.py`. A result qualifies at >= {THRESHOLD}%. "Date" means
calendar date, so two results on the same day count as one date.

## Testing

| | |
|---|---|
| Population | {population} |
| HbA1c rows | {rows} (non-numeric: {non_numeric}) |
| Patients with any HbA1c | {len(tests)} ({100 * len(tests) / population:.1f}%) |
| Years covered | {first_year}–{last_year} |
| Tests per tested patient | {dist(tests)} |
| Distinct test dates per tested patient | {dist(days)} |

The two rows above match only after rounding. There are {rows} tests on {sum(days)} distinct
patient-dates, a difference that touches {differing} patients and moves the mean from
{rows / len(tests):.2f} to {sum(days) / len(tests):.2f}.

Tests per tested patient:

| Tests | Patients |
|---|---|
{bucket_rows}

## The {high} patients with any result >= {THRESHOLD}

| | Patients |
|---|---|
| Any result >= {THRESHOLD} | {high} |
| A second result >= {THRESHOLD} on a different date (would be confirmed) | {len(confirmed)} |
| Qualifying results on one date only (would drop out) | {len(single_qual_day)} |
| Only one HbA1c ever | {len(only_one_test)} |
| A result below {THRESHOLD} dated after their first qualifying result | {len(later_low)} |
| Most recent result below {THRESHOLD} | {len(last_low)} |
| Two or more qualifying results on the same date | {len(same_day_qual)} |

Why the {len(single_qual_day)} single-date patients would drop out:

| Reason | Patients |
|---|---|
"""
        + "\n".join(f"| {k} | {v} |" for k, v in sorted(single_breakdown.items()))
        + f"""

Days between the first and second qualifying dates, for the {len(confirmed)} confirmed patients:
{dist(gaps) if gaps else "none"}.

Why 371 and not 365: Synthea simulates in 7-day steps (`generate.timestep = 604800000` ms in the
`synthea.properties` of the jar that made this data), and a yearly wellness visit falls on the
first step after a year has passed, which is 53 weeks or 371 days. Of the {gap_total} gaps between
consecutive HbA1c dates, {gap_weeks} ({100 * gap_weeks / gap_total:.0f}%) are whole weeks.

## Same-date results

- Patient-days with more than one HbA1c (any value): {same_day_any[0]}, across
  {same_day_any[1]} patients.
- Of those, days where one result is below {THRESHOLD} and another at or above it:
  {same_day_disagree}.
- Patients whose qualifying results include two on the same date: {len(same_day_qual)}.
"""
    )
    OUT.write_text(md)
    print(md)


if __name__ == "__main__":
    main()
