# Article brief: part 3, confirmation and case tiers

A self-contained brief for drafting the Medium follow-up in Claude on the web. Upload this file
with `part3_results.md`, `testing_frequency_caveat.md` and `confirmation_check.md` for the full
tables.

Every number below comes from a script in `scripts/` and appears in one of those files. The source
is named beside each figure. If a script is rerun and a number changes, the generated file is
right and this brief is out of date.

## The prompt for this part

A reader with a public health background pointed out that one HbA1c at or above 6.5% usually isn't
enough to call someone a case. Clinical diagnosis normally needs a confirming result. Part 3 adds
that rule to the explorer, plus a three-tier case classification, and reports what changed.

## The story in five points

1. **Confirmation costs fewer patients than expected.** The lab-only cohort goes from 41 to 35. 
   The combined "type 2 diabetes" text-or-HbA1c definition goes from 142 to 138.
   *(part3_results.md)*
2. **The 6 who drop out aren't borderline cases that vanish.** 5 had a later result below 6.5, and
   1 had only one HbA1c ever. All 6 also have a diabetes diagnosis or complication code.
   *(part3_results.md)*
3. **So the tiers don't move at all.** Confirmed 41, probable 128, not a case 984. Every dropout
   stays confirmed through "code plus a qualifying HbA1c". In this data, confirmation changes a
   count but not a classification. *(part3_results.md)*
4. **The probable tier is the interesting one.** 128 patients have a diabetes code but never reach
   6.5%. 26 were never tested, 36 peaked in the prediabetes range (5.7 to 6.4), and 66 never went
   above 5.7. *(part3_results.md)*
5. **A confirmation window measures the simulator, not the patients.** The median gap between the
   first two qualifying results is 371 days. Synthea advances in 7-day steps, so an annual visit
   lands 53 weeks later. The lab cohort is 18 with a 365-day window and 32 with 371 days.
   *(confirmation_check.md, part3_results.md)*

## Key numbers

| Figure | Value | Source file |
|---|---|---|
| Population | 1,153 synthetic patients | part3_results.md |
| Part 1 preset counts (unchanged) | 74 / 115 / 474 / 41 / 142 | backend tests |
| Lab-only cohort, confirmation off → on | 41 → 35 | part3_results.md |
| Text-or-HbA1c cohort, off → on | 142 → 138 | part3_results.md |
| Dropouts: later result below 6.5 / one test ever | 5 / 1 | part3_results.md |
| Window 90 / 180 / 365 / 371 / 730 days | 13 / 17 / 18 / 32 / 33 | part3_results.md |
| Median days between first two qualifying results | 371 | confirmation_check.md |
| Tiers: confirmed / probable / not a case | 41 / 128 / 984 | part3_results.md |
| Confirmed patients matching both confirmed rules | 35 of 41 | part3_results.md |
| Probable: never tested / peak 5.7–6.4 / peak below 5.7 | 26 / 36 / 66 | part3_results.md |
| Patients with any HbA1c | 465 (40%) | confirmation_check.md |
| Tests per tested patient, whole record | median 10, max 252 | confirmation_check.md |
| Patients with 50+ HbA1c tests | 40 | testing_frequency_caveat.md |
| Gaps between HbA1c dates that are whole weeks | 95% | confirmation_check.md |
| Synthea tests/year, coded patients tested at least once | median 1.6 (IQR 1.1–4.2), n=119 | testing_frequency_caveat.md |
| Synthea tests/year, all coded patients | median 1.3 (IQR 0.9–3.7), n=140 | testing_frequency_caveat.md |
| Gaps under 90 days / exactly 7 days (last 10 years) | 54% / 23% | testing_frequency_caveat.md |
| HbA1c rows dated before 1980 | 53 rows, 6 patients | NOTES.md (step 1) |

## Sourcing status: read this before citing anything

- **Confirmed from the paper itself:** Imai C, Li L, Hardie R-A, Georgiou A. *BMJ Quality &
  Safety* 2021;30(9):706–714, doi:10.1136/bmjqs-2020-012026. 6,424 people with type 2 diabetes in
  about 254 Australian general practices, July 2013 to June 2018. Median **1.6 HbA1c tests per
  patient per year** (IQR 1.2–2.2). Median adherence to guideline intervals was 50%. Available at
  <https://pmc.ncbi.nlm.nih.gov/articles/PMC8380884>.
- **Secondary sources only, so check before quoting:** the ADA diagnosis wording, which is "two
  abnormal results, from the same sample or two time points, second test without delay". The same
  applies to the testing-frequency guidance: twice a year if stable, quarterly otherwise. Check the
  current ADA Standards of Care text, section 2 and section 6.
- **Not used:** a US commercially insured cohort (testing ≤2, 3–4 and ≥5 times a year) turned up in
  search, but the page couldn't be read. Don't cite it.
- **Superseded:** a first rough look gave "about 1.4 tests a year" for Synthea's coded patients.
  The final per-person-year figure is 1.6 for tested patients, or 1.3 counting the untested.
  Don't use 1.4.

## Framing the testing caveat

Write it as a limitation of the synthetic data, not a finding about real patients.

- The typical yearly volume matches: Synthea's median of 1.6 for tested patients equals the
  Australian study's median. The spread doesn't match. Synthea's upper quartile is 4.2 tests a year
  against 2.2, and some patients are tested weekly.
- Timing matters more than volume for a confirmation rule. Synthea's tests cluster a week apart or
  exactly 53 weeks apart. Real records have irregular gaps.
- One Australian study isn't "real-world data" in general. Call it a sanity check on one dimension.

## Claims to avoid

- Don't say confirmation "barely matters" in general. It barely matters **in this synthetic
  population**, because every high-HbA1c patient also has a diabetes code.
- Don't present the 371-day median as clinical. It comes from the simulator's time step.
- Don't call the probable tier "undiagnosed" or "false positives". They have codes but no
  qualifying lab, which could reflect treatment, diagnosis on other tests, or simulation choices.
- Don't imply the project models same-day confirmation with a different test (HbA1c plus glucose).
  It doesn't.
- Patients are synthetic. Short ids like `434130` are fine to show, but names aren't in the repo.

## What's in the app now (for screenshots)

- Definition tab: a **"Require a repeat result"** switch under the HbA1c slider. With the HbA1c
  preset it moves the count from 41 to 35, and the title changes to "Custom definition".
- **Case tiers** tab: three cards (41 / 128 / 984), the rules for the selected tier with per-rule
  counts, and click-through to each patient's rule and source rows with CSV line numbers.

## How to reproduce

```
cd backend
uv run python ../scripts/confirmation_check.py   # confirmation_check.md
uv run python ../scripts/part3_results.py        # part3_results.md, testing_frequency_caveat.md
```

The testing caveat needs the full Synthea CSVs, which have birth and death dates. Everything
else also runs on the committed extract.
