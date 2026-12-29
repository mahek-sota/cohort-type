# Notes

Surprises found along the way. Decisions go in DECISIONS.md.

## Part 3, step 1: Confirmation data check

Figures come from `scripts/confirmation_check.py` unless stated otherwise.

- **Confirmation barely changes the lab cohort.** 35 of the 41 patients with a result >= 6.5 have a
  second qualifying result on a different date. Only 6 would drop out: 5 have a later result below
  6.5 and 1 has a single HbA1c ever.
- **Synthea tests HbA1c far more often than real care does.** 465 of 1,153 patients (40%) have at
  least one result, the median tested patient has 10, and 40 patients have 50 or more (max 252 in
  under 10 years). The most common gap between consecutive tests is 7 days (2,068 times), then 371
  days (1,945). HbA1c reflects about three months of glucose, so weekly repeats aren't clinically
  meaningful.
- **The confirming result is almost always a year later.** The median gap between first and second
  qualifying dates is 371 days, and so are the 25th and 75th percentiles. Synthea simulates in
  7-day steps (`generate.timestep = 604800000` ms in the generating jar's `synthea.properties`), so
  a yearly visit lands on the first step after 365 days, which is 53 weeks or 371 days. 95% of all
  gaps between HbA1c dates are whole weeks. In practice a repeat test usually comes within weeks to months, so a confirmation
  window would mostly test the simulator's schedule, not the patients.
- **HbA1c results go back to 1959.** 53 rows from 6 patients predate 1980, before HbA1c was in
  routine clinical use. Synthea applies today's care pathways to the whole simulated history. Not
  fixed: the app takes the data as it is.
- **18 of the 41 patients' most recent result is below 6.5.** Usually that's treatment working, and
  it isn't a reason to drop a confirmed case, but it shows how much a "latest value" rule would
  differ from an "ever" rule.
- **The same-date edge case doesn't occur among qualifying results.** 34 patient-days hold two HbA1c
  results (17 patients, about 12 hours apart, identical values), but none has two qualifying results,
  and none straddles 6.5. The same-date rule has to be tested on constructed data.
- **"Tests per patient" and "distinct test dates per patient" look identical, but they differ.**
  8,804 tests fall on 8,770 patient-dates. The difference touches 17 patients and moves the mean
  from 18.93 to 18.86, which rounds to the same 18.9.

## Part 3, step 2: Confirmation judgment

- **A confirmation window mostly measures Synthea's schedule.** The confirmed lab cohort is 35 with
  no window, 13 with 90 days, 18 with 365 days, and 32 with 371 days. Moving the window from 365 to
  371 days adds 14 patients, whose closest qualifying dates are exactly 53 weekly steps apart (see
  step 1). Any window near a year gives a count set by the simulator's time step.

## Part 3, step 3: Case tiers

- **On this data, the confirmation rule moves no one between tiers.** All 41 high-HbA1c patients also
  have a diabetes code. The 6 who fail confirmation are still confirmed by "code + one qualifying
  result". Confirmed 41 (35 match both rules), probable 128 (all "code, no qualifying HbA1c"), not a
  case 984. "One qualifying date, no code" matches nobody, so its tests rely on constructed data.
- **Probable is all coded patients without a high result.** 128 of the 169 coded patients never have
  an HbA1c >= 6.5. 102 of them were tested and never reached 6.5, and 26 were never tested. In Synthea this may reflect
  modelled treatment, or diagnosis on other criteria. Part 3's results should break this group down
  rather than call them "unconfirmed".

## Part 3, step 5: Article results

- **Synthea's median HbA1c testing rate matches real-world data, but its spread doesn't.** Coded
  patients tested at least once have a median of 1.6 tests a year, the same as Imai et al.'s
  Australian general-practice median. Synthea's upper quartile is 4.2 against 2.2. I expected
  Synthea to over-test across the board. It over-tests a minority, in weekly bursts.
- **A first rough estimate was wrong.** Counting tests in the 10-year window without adjusting for
  each patient's time alive gave about 1.4 a year. Per person-year it's 1.6, or 1.3 including
  untested patients.
- **One dropout has an HbA1c of 3.9%.** Patient `92edad` has 77 tests, and the most recent is
  3.9%, below the usual physiological floor of about 4%. It's left as it is, like the pre-1980
  results.

## Part 4, step 1: Reading the published algorithm

- **The specification disagrees with itself.** Its definitions say random glucose > 200 for a case,
  and its pseudocode says >= 200. Kho et al. use > 125 for fasting glucose where the specification
  uses >= 125.
- **A high HbA1c alone never makes a case.** Every path needs a type 2 code or a type 2 medication,
  so a lab-only definition like the HbA1c preset has no equivalent.
- **Starting insulin first blocks a patient completely.** With a type 2 code and both kinds of drug,
  the type 2 drug must come strictly first. Otherwise no path matches, whatever the labs show.
- **The published version doesn't ask for repeat labs either.** One abnormal result is enough. The
  redundancy comes from needing two kinds of evidence, not two tests.
- **Prescribed drugs newer than 2011 don't count.** The validated list has no SGLT2 inhibitors and
  only one GLP-1 drug.

## Part 4, step 2: Data check

Figures come from `scripts/emerge_data_check.py`.

- **Most patients on premixed insulin have it for prediabetes.** 61 of 81, by the recorded reason.
  It's the most common diabetes drug here, ahead of metformin (47 patients).
- **Glucose stops at exactly 200.** No result is above it and one patient has two results at it. A
  "> 200" rule can never match, and ">= 200" can match one patient at most.
- **There is no fasting glucose at all**, and no type 1 diabetes. The type 1 exclusion can't remove
  anyone, so only constructed data can test it.
- **Each diagnosis code appears once per patient.** Two dates with a type 2 code are possible only
  when a patient has two different codes, such as the diagnosis and a complication.
- **440 patients have a glucose meter, but only 116 have a diabetes drug.** Supplies are recorded far
  more widely than treatment, so they could rule out many controls.
- **Only 532 of 1,153 patients have a glucose test.** Controls need one, so at least 621 patients
  can't be controls whatever else is true.

## Part 4, step 3: Translation

- **My coded cohort and the algorithm's type 2 list are the same seven codes.** That came from ICD-9's
  own definitions, not from copying mine. So any case with a type 2 code is in the 169 by
  construction, and that part of the overlap shouldn't be presented as agreement.
- **Every patient with a glucose meter has a prediabetes or type 2 code.** Both already exclude
  controls, so the supplies rule can't remove anyone extra.
- **"Wellness" encounters include death certifications**, and "ambulatory" includes telemedicine.
  Encounter class alone isn't enough to mean an in-person visit.
- **Published code lists age.** All 12 meter and sensor codes are retired in RxNorm, and the insulin
  list misses the current codes for ordinary human insulin.

## Part 4, step 4: Running the algorithm

- **115 cases, 58 controls, 980 neither.** Path 1 has 5 patients, path 2 has 33, path 3 has 19,
  path 4 has none and path 5 has 58.
- **Path 5 is the biggest, although I expected it to be held back.** Each code appears once per
  patient, so it needs two different type 2 codes on different dates, and 58 insulin patients have
  that.
- **620 patients are "neither" only because they have no glucose test.** They meet every other
  control rule.
- **54 patients with a type 2 code aren't cases.** 34 have no diabetes medication on the lists and no
  abnormal lab. 11 are on insulin alone with codes on only one date. 9 have both drugs, but the type
  2 drug didn't come first.

## Part 4, step 5: The comparison

Figures come from `scripts/part4_results.py`.

- **The algorithm found nobody my coded cohort didn't.** All 115 cases are in the 169. The shared
  codes make that nearly automatic. The difference is the 54 it leaves out.
- **It matches 40 of my 41 confirmed patients and 75 of my 128 probable ones.** The one confirmed
  patient it leaves out takes insulin and has type 2 codes on only one date.
- **51 of the 58 path 5 cases have no diabetes diagnosis code.** They have complication codes and
  insulin prescribed for prediabetes. 33 of the 58 never had an HbA1c of 4.0% or more.
- **Medications find no new people, but 75 of the 115 cases depend on them.** Every patient on a
  diabetes drug already has a type 2 code.
- **All 18 patients whose HbA1c came down were on a diabetes drug at the time.** Of the 23 still
  high, only 3 were.
- **The nine whose type 2 drug wasn't first all got both drugs on the same date.** Counting that as
  "before" would add 9 cases. Dropping the kidney code would remove 18, all from path 5.
- **The > 200 or >= 200 question didn't matter.** The one patient at 200 isn't a case either way.

## Part 4, step 6: The tab

- **One patient's result rests on 641 rows.** Weekly prescriptions and labs for years. Folded, it's 16.
- **Glucose is often recorded twice for one draw**, as blood and as serum or plasma, with the same
  value. The panel names the specimen so they don't look like duplicates.

## Part 4, step 7: Article brief

- **The algorithm leaves out a patient with 13 high HbA1c results and a type 2 diagnosis code.**
  `a0f6ff` got **one dose** of insulin during a hospital procedure, which rules out the path for a
  code plus an abnormal lab. The insulin path needs type 2 codes on two dates, and this data records
  each code once. Without that dose, they would be a case. I first wrote that they "started
  insulin", which was wrong.
- **All six regular insulin orders are single doses during a hospital admission.** The published rule
  can't tell those from ongoing treatment. Ignoring them would add one case, `a0f6ff`.
- **Two counts match by coincidence.** The "type 2 diabetes" text preset and the algorithm both find
  115 patients but share 79, and there are 58 controls and 58 path 5 cases.
