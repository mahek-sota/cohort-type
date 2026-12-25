# Part 3 screenshots

Captured by `scripts/capture_part3_screens.py` (`uv run scripts/capture_part3_screens.py` with
`make dev` running) at a 1280×800 viewport and 2× scale. Every number shown was checked against
the expected values before capture. Patients are synthetic.

| File | Caption | Alt text |
|---|---|---|
| `01_switch_off.png` | One HbA1c result at or above 6.5% is enough: 41 patients. | The definition builder with the "Any HbA1c at or above 6.5" preset selected and the "Require a repeat result" switch off. The count reads 41, 3.6% of 1,153 patients. |
| `02_switch_on.png` | Requiring a repeat result on a different date drops the count to 35. | The same builder with "Require a repeat result" switched on. The title changes to "Custom definition" and the count reads 35, 3.0% of 1,153 patients. |
| `03_switch_toggle.gif` | Toggling the repeat-result rule: 41, then 35, then 41. | Animation of the "Require a repeat result" switch going off, on, then off, with the count changing from 41 to 35 and back to 41. |
| `04_confirmed_evidence.png` | A patient who passes the repeat rule, with every qualifying HbA1c traced to its CSV line. | Evidence panel for patient 01077f under the repeat rule: 17 HbA1c results of 6.9%, on dates from 2012-07-20 to 2021-09-17, each with its observations.csv line number. |
| `05_tiers_overview.png` | Every patient sorted into three tiers: 41 confirmed, 128 probable, 984 not a case. | The Case tiers tab with three cards: Confirmed 41 (3.6% of 1,153), Probable 128 (11.1%), Not a case 984 (85.3%). Below them, the confirmed rules: two qualifying HbA1c results on different dates (35 patients), or a diabetes code plus a qualifying HbA1c (41 patients). |
| `06_tier_dropout.png` | Fails the repeat rule, still confirmed: one high result plus a diagnosis code. | Patient 434130 in the Confirmed tier, by the rule "A diabetes diagnosis or complication code, and an HbA1c at or above 6.5%". Two records: Diabetes mellitus type 2 on 2004-07-19 (conditions.csv line 25258) and one HbA1c of 7.6% on 2004-07-20 (observations.csv line 488249). |
| `07_tier_probable.png` | Probable: a diabetes code, but no HbA1c ever reaches 6.5%. | The Probable tier selected (128 patients; 0 match "one qualifying date, no code"). Patient 03e5be is open, placed by "A diabetes diagnosis or complication code, but no HbA1c at or above 6.5%", with one record: Disorder of kidney due to diabetes mellitus on 2018-07-06 (conditions.csv line 10863). |

## Fixed rules for which patient is shown

- `04`: the lowest patient id among the 35 who pass the repeat rule.
- `06`: patient 434130, one of the 6 who fail the repeat rule. Chosen by name in the brief.
- `07`: the lowest patient id in the probable tier.

## Notes for the article

- `04` is tall (17 rows), because the fixed rule picks a patient with many results. Crop to the
  first few rows if it's too long for the page. The header line "Counts because of 17 records"
  keeps the total visible.
- In `06`, the diagnosis code is dated the day before the HbA1c. That's the record as Synthea
  wrote it.
