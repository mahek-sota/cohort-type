# Part 4 screenshots

Captured by `scripts/capture_part4_screens.py` (`uv run scripts/capture_part4_screens.py` with
`make dev` running) at a 1280×800 viewport and 2× scale. The counts, patients and key records shown
were checked against the expected values before capture. Patients are synthetic.

| File | Caption | Alt text |
|---|---|---|
| `01_overview.png` | A published algorithm, translated to this data: 115 cases, 58 controls, and 980 patients it can't label. | The Published algorithm tab with three cards: Case 115 (10.0% of 1,153), Control 58 (5.0%), Neither 980 (85.0%). Below them, the five case paths with 5, 33, 19, 0 and 58 patients. |
| `02_path5_no_diagnosis.png` | A case with no diabetes diagnosis code: three complication codes, plus insulin that the data says was prescribed for prediabetes. | Evidence panel for patient 4f2248, a case by path 5. Three condition records from 1997 to 2013: disorder of kidney due to diabetes, then microalbuminuria and proteinuria due to type 2 diabetes. Insulin prescriptions start on 2020-01-03. |
| `03_left_out.png` | Not a case: a type 2 diagnosis and 13 high HbA1c results, but a single dose of insulin during a hospital procedure takes this patient off the path they would have matched. | Evidence panel for patient a0f6ff, labelled "Has a type 2 code, but fits no case path". It shows Diabetes mellitus type 2 on 2016-12-25, 13 HbA1c results of 7.1% or 7.2% from 2016 to 2026, and one insulin record on 2024-03-03. |
| `04_date_order.png` | Order matters: metformin in 2018, insulin in 2020, so this patient is a case. | Evidence panel for patient 539bfb, a case by path 1. Metformin first appears on 2018-11-24 and insulin on 2020-11-14, with type 2 diabetes diagnosed on 2018-11-24. |
| `05_no_glucose_test.png` | Most "neither" patients are missing one thing: a glucose test. | The Neither card selected, with the requirement "At least one glucose test" highlighted at 621 patients. Patient 0138f0 is open and fails only that requirement, with the note "There's no record to show, because the result comes from what's missing." |

## Which patient is shown

- `02`, `03` and `04`: named in the brief.
- `05`: the lowest patient id that fails only the glucose requirement.

## Notes for the article

- `03` is tall, because it shows every HbA1c result. Crop it after the first few if it's too long, and
  keep the 2024 insulin record in view or mention it in the text.
- In `03`, the panel doesn't show that the insulin was a single dose. Its start and stop times in
  `medications.csv` are the same, during a hospital admission.
- In `02`, the reason for the insulin isn't on screen. It's in the `REASONDESCRIPTION` column of
  `medications.csv`.
- In `05`, 621 patients have no glucose test. 620 is the number missing only that. The other patient
  also has too few visits.
