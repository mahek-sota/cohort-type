# Translating the eMERGE algorithm to this data

The published algorithm uses ICD-9-CM, RxNorm ingredient and LOINC codes. This data uses SNOMED,
RxNorm product and LOINC codes. This page maps one to the other. The published side is in
[emerge_t2dm.md](emerge_t2dm.md), and the same mapping is in code as `CODE_SETS` in
`backend/src/phenoctx/emerge.py`.

**The mapping was fixed before any case or control was counted.** This is my translation, not an
official one.

## Sources for the mapping

- **ICD-9-CM:** the CDC's tabular list, October 2011 edition
  ([archived copy](https://web.archive.org/web/20111018021330/http://ftp.cdc.gov/pub/Health_Statistics/NCHS/Publications/ICD9-CM/2011/Dtab12.zip)),
  and the [CMS version 32 code titles](https://www.cms.gov/medicare/coding/icd9providerdiagnosticcodes/downloads/icd-9-cm-v32-master-descriptions.zip).
- **RxNorm:** the National Library of Medicine's [RxNav API](https://lhncbc.nlm.nih.gov/RxNav/),
  looked up on 2026-12-28.
- **SNOMED:** descriptions in the data. The 2025 PheKB algorithm (emerge_t2dm.md, section 7) also
  lists 44054006 for type 2, 46635009 for type 1, and 714628002 for prediabetes, which it pairs with
  ICD-9 790.29.

## Diagnoses

| Published criterion | Published codes | Codes in this data | Rationale |
| --- | --- | --- | --- |
| Type 1 exclusion | 250.x1, 250.x3 | none (46635009 is looked for) | No type 1 code exists here |
| Type 2 diagnosis, cases | 250.x0, 250.x2, except 250.10 and 250.12 | 44054006 type 2 diabetes | 250.00 |
| | | 90781000119102 microalbuminuria, 157141000119108 proteinuria, due to type 2 | 250.4, renal manifestations |
| | | 368581000119106 neuropathy due to type 2 | 250.6, neurological manifestations |
| | | 97331000119101 macular edema and retinopathy, 1551000119108 nonproliferative retinopathy, due to type 2 | 250.5, ophthalmic manifestations |
| | | 127013003 kidney disorder due to diabetes, **no type stated** | 250.4. ICD-9-CM defines the fifth digits 0 and 2 as "type II **or unspecified type**" |
| Control exclusion: diabetes | 250.xx | All seven codes above, and 46635009 | Same codes |
| Control exclusion: abnormal glucose | 790.2, 790.21, 790.22, 790.29 | 714628002 prediabetes, 80394007 hyperglycemia | ICD-9-CM lists "Pre-diabetes NOS" and "Hyperglycemia NOS" under 790.29 |
| Control exclusion: dysmetabolic syndrome X | 277.7 | 237602007 metabolic syndrome X | Same condition |
| Control exclusion: glycosuria, gestational diabetes and abnormal glucose in pregnancy | 791.5, 648.0x, 648.8x | none | No condition codes for these exist here |

## Medications

| Published criterion | Published codes | Codes in this data | Rationale |
| --- | --- | --- | --- |
| Type 2 medication | 17 ingredient entries | 860975 metformin | RxNorm ingredient 6809, on the list. The other listed drugs don't occur |
| Insulin or pramlintide | 8 insulin codes, 139953 | 106892 premixed insulin, 311034 regular insulin | Matched on the published name "insulin", see deviation 2 |
| Not on the list | | 897122 liraglutide | Used by no rule. Kept for the comparison only |

The medication date is START, the prescription date. As published, the rules use each group's
earliest date.

## Labs

| Published criterion | Published codes | Codes in this data | Case cut-off | Control cut-off |
| --- | --- | --- | --- | --- |
| Random glucose | 2339-0, 2345-7 | the same | ≥ 200 mg/dl | ≥ 110 mg/dl |
| Fasting glucose | 1558-6 | none | ≥ 125 mg/dl, never applies | ≥ 110 mg/dl, never applies |
| HbA1c | 4548-4, 17856-6, 4549-2, 17855-8 | 4548-4 | ≥ 6.5% | ≥ 6.0% |

## Visits and supplies

| Published criterion | Codes in this data | Rationale |
| --- | --- | --- |
| C1, in-person outpatient visits on 2 or more dates | Encounters classed ambulatory, outpatient or wellness, except 448337001 telemedicine and 308646001 death certification | "Face-to-face outpatient clinic encounters". Emergency, urgent care, inpatient, virtual, home, nursing facility and hospice encounters aren't clinic visits. The two exceptions sit in the included classes but aren't in-person visits by the patient |
| C5, diabetic supplies | 337414009 blood glucose meter | The published list covers meters, sensors and insulin syringes. Test strips and lancets aren't on it, and every patient with those has a meter anyway |

## What this data can't fully evaluate

| Criterion | What's missing | How it's handled |
| --- | --- | --- |
| Type 1 exclusion | No type 1 diagnosis | Evaluated as published, removes nobody |
| Fasting glucose | No fasting test or fasting status | All glucose is treated as random, as [Kho et al.](https://pmc.ncbi.nlm.nih.gov/articles/PMC3277617/) assumed when fasting status was unavailable |
| Physician-entered diagnosis, path 5 | Who entered a diagnosis | Every conditions row counts, because each belongs to an encounter and billing is in separate files. Each code appears once per patient, so two dates need two different codes, and path 5 will find fewer patients than in real records |
| Family history, C6 and V18.0 | No family history | Treated as none, the published default for a missing value. It excludes nobody |
| Diabetes screening, V77.1 in C4 | No condition code | Not applied. Prenatal urine tests are recorded as procedures, not diagnoses, so they aren't substituted |
| Insulin syringes, C5 | Only a generic syringe, 2 patients | Not mapped. Insulin itself is covered by the medication rule |

The missing family history and screening codes can only make the control group **larger** than the
published rules would. The missing repeat diagnoses can only make path 5 **smaller**.

## Decisions on the ambiguities

These settle section 6 of emerge_t2dm.md. All follow the proposals made there.

| # | Decision |
| --- | --- |
| A1 | Case cut-offs: random ≥ 200, fasting ≥ 125. The results will also report > 200 |
| A2 | Control random glucose ≥ 110 |
| A3 | A type 2 medication must start strictly before insulin. The results will report how many patients this leaves out |
| A4 | Distinct dates, not records |
| A5 | The visit definition above |
| A6 | No age rule. The results will report how many cases and controls are under 18 |
| A7, A8 | The original 2011 lists, not the updated ones |
| A9 | Supplies count for controls only |
| A10 | Code tables are taken from the PheKB specification |

## Deviations from the published algorithm

1. **Vocabulary.** SNOMED codes stand in for ICD-9-CM throughout.
2. **Insulin is matched by name, not code.** RxNorm's current ingredients for these two products are
   insulin isophane (1605101) and regular human insulin (253182). Neither is among the 8 published
   codes, although the published list's only name for all 8 is "insulin". Matching codes literally
   would mean this data has no insulin users.
3. **Supplies are matched by meaning.** The published codes are RxNorm and the data's are SNOMED.
4. **Physician entry isn't checked** (path 5).
5. **Family history and screening codes aren't applied** (C4, C6).
