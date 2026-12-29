# Article brief: part 4, the published algorithm

A self-contained brief for drafting the Medium follow-up in Claude on the web. Upload this file
with `part4_results.md`, `emerge_data_check.md`, `docs/emerge_t2dm.md` and `docs/emerge_mapping.md`
for the full tables and rules.

Every number below comes from a generated file, a documented source, or the app itself, and the
source is named beside each figure. `scripts/check_part4_brief.py` checks them all. If a script is
rerun and a number changes, the generated file is right and this brief is out of date.

## The prompt for this part

Parts 1 to 3 compared definitions I made up. Part 4 asks how they compare with one that experts
published and checked against patient charts: the eMERGE type 2 diabetes algorithm. I ran it on the
same 1,153 synthetic patients.

## The story in five points

1. **The published algorithm says 115.** It also finds 58 controls and leaves 980 as neither. "How
   many diabetics are there?" gets one more answer, and this one admits it can't label most people.
   *(part4_results.md)*
2. **It found nobody new. It was stricter with the people I already had.** All 115 cases are in my
   coded cohort of 169, and it leaves out the other 54. It keeps 40 of my 41 confirmed patients but
   only 75 of my 128 probable ones. *(part4_results.md)*
3. **Its biggest group is the least convincing.** Path 5 has 58 of the 115 cases, and 51 of those
   have no type 2 diagnosis code. They have complication codes, plus insulin prescribed for
   prediabetes. For 33 of the 58, HbA1c never reached 4.0%. The rules worked as written. The
   synthetic records don't look like the ones they were written for. *(part4_results.md)*
4. **Medications found no new patients, but most cases depend on them.** All 116 patients on a
   diabetes drug already had a type 2 code. Remove every prescription and 75 of the 115 cases
   disappear. *(part4_results.md)*
5. **Medications explain "ever vs now".** 18 patients once had an HbA1c at or above 6.5% but are
   below it on their latest test. All 18 were on a diabetes drug at that test. Of the 23 still high,
   only 3 were. *(part4_results.md)*

**A patient to tell it through:** `a0f6ff` has a type 2 diagnosis code and 13 HbA1c results at or
above 6.5%, and is confirmed in my tiers. The algorithm says neither, because of **one dose of
insulin** given during a hospital procedure in 2024. The published rule counts any insulin order. That
rules out the path for a code plus an abnormal lab, and the insulin path needs type 2 codes on two
dates, while this data records each code once. Without that dose, they would be a case.
*(the app, Published algorithm tab, and part4_results.md)*

## Key numbers

| Figure | Value | Source file |
|---|---|---|
| Population | 1,153 synthetic patients | part4_results.md |
| Case / control / neither | 115 / 58 / 980 | part4_results.md |
| Paths 1 / 2 / 3 / 4 / 5 | 5 / 33 / 19 / 0 / 58 | part4_results.md |
| Coded cohort: cases / neither | 115 / 54 of 169 | part4_results.md |
| Confirmed tier: cases / neither | 40 / 1 of 41 | part4_results.md |
| Probable tier: cases / neither | 75 / 53 of 128 | part4_results.md |
| Exact SNOMED code preset: patients / cases | 74 / 64 | part4_results.md |
| "Type 2 diabetes" text preset: patients / cases | 115 / 79 | part4_results.md |
| "Diabet" text preset: patients / cases | 474 / 115 | part4_results.md |
| HbA1c preset: patients / cases | 41 / 40 | part4_results.md |
| Text-or-HbA1c preset: patients / cases | 142 / 105 | part4_results.md |
| Left out: no listed drug and no abnormal lab | 34 | part4_results.md |
| Left out: insulin only, codes on one date | 11 | part4_results.md |
| Left out: both drugs first prescribed on the same date | 9 | part4_results.md |
| Not a control only because glucose was never tested | 620 | part4_results.md |
| Path 5 cases with no type 2 diagnosis code | 51 of 58 | part4_results.md |
| Path 5 cases whose highest HbA1c is below 4.0% | 33 of 58 | part4_results.md |
| Cases that need their medication evidence | 75 of 115 | part4_results.md |
| Latest HbA1c back below 6.5%: on a drug at that test | 18 of 18 | part4_results.md |
| Latest HbA1c still high: on a drug at that test | 3 of 23 | part4_results.md |
| Cases if the kidney code isn't counted as type 2 | 97 (18 fewer) | part4_results.md |
| Cases if a same-date drug counts as "before" insulin | 124 (9 more) | part4_results.md |
| Cases if single hospital doses of insulin are ignored | 116 (1 more) | part4_results.md |
| Cases with glucose > 200 instead of >= 200 | 115 (no change) | part4_results.md |
| Patients on insulin prescribed for prediabetes | 61 of 81 on premixed insulin | emerge_data_check.md |
| Glucose meter / any diabetes drug | 440 / 116 patients | emerge_data_check.md |
| Published chart review, cases confirmed at three sites | 56 of 57, 50 of 50, 99 of 100 | docs/emerge_t2dm.md |
| Published chart review, controls confirmed | 43 of 43, 50 of 50, 49 of 50 | docs/emerge_t2dm.md |

Two pairs that look alike and aren't:

- The "type 2 diabetes" text preset and the algorithm both count 115 patients, but share only 79.
- 58 is both the number of controls and the number of path 5 cases. They're different people.

## Sourcing status: read this before citing anything

- **Read in full from the primary source:**
  - Kho AN, et al. *Use of diverse electronic medical record systems to identify genetic risk for
    type 2 diabetes within a genome-wide association study.* JAMIA 2012;19(2):212–218.
    <https://pmc.ncbi.nlm.nih.gov/articles/PMC3277617/>. The source of the chart review figures.
  - Pacheco JA, et al. *Automatically detecting problem list omissions of type 2 diabetes cases using
    electronic medical records.* AMIA Annu Symp Proc 2011:1062–1069.
    <https://pmc.ncbi.nlm.nih.gov/articles/PMC3243294/>
- **Primary, but read from archived copies:** the PheKB specification (Pacheco and Thompson, 19
  August 2011), which my version follows, and the Kho online appendix. The live PheKB site's security
  certificate couldn't be verified. Link the
  [archived specification](https://web.archive.org/web/20260812184402/https://phekb.org/sites/phenotype/files/T2DM-algorithm.pdf).
- **Read but not run:** the authors' own executable version. I checked its rule text against mine.
- **My own work, not published:** the translation from ICD-9 to SNOMED. No official one was found.
- **Not sourced, so check before printing:** that an HbA1c below 4.0% is unusually low, and that
  insulin isn't a usual treatment for prediabetes. Both are general clinical knowledge here. Cite
  something or have a clinician confirm them.
- **Not verified on the live site:** whether PheKB has changed the algorithm since. A different 2025
  version exists there. I used the 2011 one because it's the one with the published chart review.

## Framing the translation

Say early that this is **a translation of the algorithm**, not the algorithm itself.

- **The rules are as published. The codes are mine.** The original uses ICD-9 and this data uses
  SNOMED.
- **One mapping matters.** "Disorder of kidney due to diabetes" names no type. I count it as type 2
  because ICD-9 puts "type II or unspecified type" together. Without it there are 97 cases.
- **Some rules had nothing to test.** This data has no type 1 diabetes, no family history, no fasting
  glucose, and no record of who entered a diagnosis. So the type 1 exclusion was never tested, and
  family history couldn't be checked for any of the 58 controls.
- **The mapping was fixed before any cases were counted**, and other readings are reported rather
  than adopted.

## Claims to avoid

- Don't say the algorithm "validates" my definitions, or call the overlap agreement. Its type 2 codes
  are the same seven as my coded cohort, so the overlap is close to automatic.
- Don't say the algorithm failed, or that mine is better. There's no chart review here, so nobody
  knows the right answer. The mismatch is with synthetic data.
- Don't quote the published chart review as if it applies to this run. It covers real records at
  three sites.
- Don't call "neither" patients healthy or undiagnosed. For 620 of them, the only thing missing is a
  glucose test.
- Don't say the drugs lowered HbA1c. In simulated records, 18 of 18 against 3 of 23 is an
  association.
- Don't say medications "added nothing". They added no new people, but 75 cases rest on them.
- Don't say the 9 left-out patients with both drugs took insulin "first". The two drugs started on
  the same date.
- Don't say `a0f6ff` "started insulin" or was treated with it. It was a single dose.
- Don't mix the tab's control counts with `part4_results.md`. The tab counts only "neither" patients,
  and the file counts everyone.
- Patients are synthetic. Short ids like `a0f6ff` are fine to show.

## What to screenshot

These are already captured in `article_assets/part4_screens/`, numbered as below, with captions and
alt text in its `README.md`. All come from the **Published algorithm** tab, after `make dev`:

1. **The overview.** Case selected, no patient open: the 115 / 58 / 980 cards and the five paths.
   This is the lead image.
2. **A path 5 case.** Select Path 5, then patient `4f2248`: three complication codes, insulin, and no
   diagnosis code. The panel doesn't show why insulin was prescribed, so say so in the caption.
3. **The patient it misses.** Select Neither, then C4, then patient `a0f6ff`. The list is in
   id order, so page through it. The HbA1c results are folded, so click "Show more" under them. Say in the
   caption that the 2024 insulin was a single dose, because the panel doesn't show that.
4. **Date order.** Select Path 1, then patient `539bfb`: metformin in 2018, insulin in 2020.
5. **The missing glucose test.** Select Neither, then C2, and open any patient with 0 records. The
   panel says the result comes from what's missing.

## How to reproduce

```
cd backend
uv run python ../scripts/part4_results.py       # part4_results.md
uv run python ../scripts/check_part4_brief.py   # checks this brief
uv run ../scripts/capture_part4_screens.py      # part4_screens/, with the app running
```

`part4_results.py` needs the full CSVs. `emerge_data_check.md` needs the original export, as
described in its script. The brief check and the app run on the committed extract.
