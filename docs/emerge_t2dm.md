# The eMERGE type 2 diabetes algorithm, as published

What the published algorithm says, before any translation to this project's data. Nothing here is
filled in from memory. Where sources disagree or are silent, [section 6](#6-ambiguities) says so.
All sources were read on 2026-12-24.

## 1. Sources

| Tag | Source | How it was read |
| --- | --- | --- |
| **[Kho]** | Kho et al. 2012, JAMIA 19(2):212–218, [PMC3277617](https://pmc.ncbi.nlm.nih.gov/articles/PMC3277617/) | Full text and Figures 1 and 2, on PMC |
| **[Kho-S]** | Kho et al., online appendix (Supplementary Tables 1–3) | PDF, [archived copy of the PMC file](https://web.archive.org/web/20220210003614/https://www.ncbi.nlm.nih.gov/pmc/articles/PMC3277617/bin/supp_amiajnl-2011-000439_Kho_Diabetes_Online_Appendix.pdf) |
| **[Pach]** | Pacheco et al. 2011, AMIA Annu Symp Proc 1062–1069, [PMC3243294](https://pmc.ncbi.nlm.nih.gov/articles/PMC3243294/) | Full text, Table 1 and Figure 1, on PMC |
| **[PheKB]** | Pacheco & Thompson, "Type 2 Diabetes Mellitus Electronic Medical Record Case and Control Selection Algorithms", 19 August 2011. The specification attached to [PheKB phenotype 18](https://phekb.org/phenotype/type-2-diabetes-mellitus) | PDF, [archived copy](https://web.archive.org/web/20260812184402/https://phekb.org/sites/phenotype/files/T2DM-algorithm.pdf), including both flowcharts, Algorithms 1–14 and Tables 1–9 |
| **[KNIME]** | `T2D-worfklows.zip` (sic), the authors' executable version, attached to the PheKB entry | Rule text read from the workflow XML, [archived copy](https://web.archive.org/web/20220420014500/https://phekb.org/sites/phenotype/files/T2D-worfklows.zip). Not run |
| **[OMOP]** | "eMERGE OMOP MS SQL version of the original T2DM case algorithm", attached to the PheKB entry. Cases only | SQL text, [archived copy](https://web.archive.org/web/20220420041710/https://phekb.org/sites/phenotype/files/eMerge%20Type%202%20Diabetes%20Mellitus%20Case%20V1.zip). Not run |
| **[Dict]** | `NU_T2D_Data_Dictionary.xls`, attached to the PheKB entry | Spreadsheet, [archived copy](https://web.archive.org/web/20220419214317/https://phekb.org/sites/phenotype/files/NU_T2D_Data_Dictionary.xls) |

**The PheKB material is from Internet Archive copies.** The live site's certificate couldn't be
verified from this machine. The archived entry page is dated 2026-09-15 and marks the phenotype
"Final". The specification PDF is byte-identical in the 2013 and 2026 snapshots (SHA-256
`3b341dcf1b737a6891c2325aaf05eb76c905db2ae0312f4074d50abfbbfc51ab`).

[PheKB] is the most complete source: it is the only one with pseudocode for every path, the insulin
codes and the supply codes. The papers describe the same algorithm in prose and flowcharts.

## 2. Cases

### Type 1 exclusion, applied first

Any type 1 diagnosis code, ever, on any date, rules a patient out of every case path. All five paths
in the pseudocode require a type 1 count of zero. [PheKB Algorithm 1, Figure 1] [Kho Figure 1]
[Pach text, Figure 1]

### The five case paths

Numbered as in [PheKB Algorithm 1]. The two papers' flowcharts show the same five routes
[Kho Figure 1] [Pach Figure 1], and [KNIME] implements the same five rules.

| Path | Type 2 code | Insulin or pramlintide | Type 2 medication | Also required |
| --- | --- | --- | --- | --- |
| 1 | yes | yes | yes | First type 2 medication date is **before** first insulin date |
| 2 | yes | no | yes | nothing else |
| 3 | yes | no | no | An abnormal lab |
| 4 | **no** | not checked | yes | An abnormal lab |
| 5 | yes | yes | no | Type 2 code entered by a physician on **2 or more** distinct dates |

Anyone else gets the status "unknown". The paths can't overlap, so each case matches exactly one.

Two consequences follow from the pseudocode:

- **Insulin first, or on the same date, is not a case.** Path 1 needs a strict "before", and path 5
  needs no type 2 medication at all. A patient with a type 2 code whose first insulin came first
  matches no path, whatever their labs or number of diagnoses. The flowcharts give that box no "no"
  exit. (The prose can be read differently, see [A3](#6-ambiguities).)
- **An HbA1c or glucose result alone never makes a case.** Every path needs a type 2 code or a
  type 2 medication.

### Abnormal lab, for cases

| Test | [Kho] text and Figure 1 | [Pach] Figure 1 caption | [PheKB] §2.1 definition | [PheKB] Algorithm 6, [KNIME], [OMOP] |
| --- | --- | --- | --- | --- |
| Random glucose, mg/dl | > 200 | > 200 | > 200 | **≥ 200** |
| Fasting glucose, mg/dl | > 125 | ≥ 125 | ≥ 125 | **≥ 125** |
| HbA1c, % | ≥ 6.5 | ≥ 6.5 | ≥ 6.5 | **≥ 6.5** |

One result is enough. [PheKB Algorithm 6] takes any qualifying lab, and the inputs are maximum
values. No source asks for a repeat test.

## 3. Controls

One path, and every criterion must hold. [PheKB Algorithm 8, Figure 2] [Kho Figure 2 and text]

| # | Criterion | Source |
| --- | --- | --- |
| C1 | In-person clinician visits on 2 or more distinct dates. [PheKB] says "face-to-face outpatient clinic encounters" and filters on encounter type "office" | [PheKB §2.2 item 9, Algorithm 12] [Kho text, Figure 2] |
| C2 | At least 1 glucose test, fasting or random. An HbA1c doesn't count | [PheKB Algorithm 10] [Kho Figure 2] |
| C3 | No abnormal lab, using the lower control thresholds below | [PheKB Algorithm 11] [Kho text, Figure 2] |
| C4 | No diabetes or related diagnosis code (section 4) | [PheKB Algorithm 9, Table 9] [Kho text, Kho-S Table 3] |
| C5 | No type 2 medication, insulin, pramlintide or diabetic supplies | [PheKB Algorithm 13] [Kho text, Figure 2] |
| C6 | No family history of diabetes, type 1 or type 2, from the record or a questionnaire | [PheKB Algorithm 14] [Kho text, Figure 2] |

Abnormal lab, for controls:

| Test | [Kho] text and Figure 2 | [PheKB] §2.2 definition | [PheKB] Algorithm 11, [KNIME] |
| --- | --- | --- | --- |
| Random glucose, mg/dl | ≥ 110 | > 110 | **≥ 110** |
| Fasting glucose, mg/dl | ≥ 110 | ≥ 110 | **≥ 110** |
| HbA1c, % | ≥ 6.0 | ≥ 6.0 | **≥ 6.0** |

[Kho] explains the low glucose cut-off: fasting status was often unavailable, so they assumed no
result was fasting and accepted lower sensitivity for higher specificity.

**Missing data.** Missing counts default to 0, missing family history defaults to 0 (none), and
missing dates and labs stay null. [PheKB Tables 1 and 2] So a site with no family history data would
pass everyone on C6.

**"Neither" is this project's label.** The published case and control algorithms run separately and
return {case, unknown} and {control, unknown}. No patient can be both: every case has a type 2 code
or a type 2 medication, and C4 and C5 exclude both.

## 4. Code lists

### Diagnosis codes (ICD-9-CM)

| Use | Codes | Source |
| --- | --- | --- |
| Type 1 exclusion | 250.x1, 250.x3 | [PheKB Table 3] [Pach text] [Dict] |
| Type 2 | 250.x0, 250.x2, except 250.10 and 250.12 (ketoacidosis, closely associated with type 1) | [PheKB Table 4] [Kho text] [Dict] |
| Control exclusion | 250.xx diabetes; 790.21 impaired fasting glucose; 790.22 impaired oral glucose tolerance; 790.2 and 790.29 abnormal glucose, not otherwise specified; 648.8x abnormal glucose in pregnancy; 648.0x gestational diabetes; 791.5 glycosuria; 277.7 dysmetabolic syndrome X; V18.0 family history of diabetes; V77.1 screening for diabetes | [PheKB Table 9] [Kho-S Table 3], identical |

250.10 and 250.12 don't count as type 2 evidence for a case, but they still exclude a control,
because C4 uses all of 250.xx.

### Medications (RxNorm ingredient codes)

**Type 2 medications**, 17 rows, identical in [PheKB Table 6], [Kho-S Table 1] and [Pach Table 1].
Class names are from [Pach Table 1].

| Class | Medications (RxCUI) |
| --- | --- |
| Sulfonylureas | acetohexamide (173), tolazamide (10633), chlorpropamide (2404), glipizide (4821, and 217360 for Glucotrol XL), glyburide (4815), glimepiride (25789) |
| Meglitinides | repaglinide (73044), nateglinide (274332) |
| Biguanides | metformin (6809) |
| Thiazolidinediones | rosiglitazone (84108), pioglitazone (33738), troglitazone (72610) |
| Alpha-glucosidase inhibitors | acarbose (16681), miglitol (30009) |
| DPP-IV inhibitor | sitagliptin (593411) |
| Injectables | exenatide (60548) |

**"Type 1 medications"**, the specification's name for insulin and pramlintide [PheKB Table 5]:

- insulin: 139825, 274783, 314684, 352385, 400008, 51428, 5856, 86009
- pramlintide (Symlin): 139953

### Labs (LOINC)

Identical in [PheKB Table 7] and [Kho-S Table 2].

| Test | LOINC |
| --- | --- |
| Fasting glucose | 1558-6 |
| Random glucose | 2339-0, 2345-7 |
| HbA1c | 4548-4, 17856-6, 4549-2, 17855-8 |

### Diabetic supplies, controls only

[PheKB Table 8] is the only source with codes.

- Glucose meters and sensors: 126958, 412956, 412959, 637321, 668291, 668370, 686655, 692383,
  748611, 880998, 881056, 751128
- Insulin syringes: 847187, 847191, 847197, 847203, 847207, 847211, 847230, 847239, 847252, 847256,
  847259, 847263, 847278, 847416, 847417, 806905, 806903, 408119

## 5. Temporal rules

There are only three:

1. **Path 1:** first type 2 medication date strictly before first insulin date.
   [PheKB Algorithms 1, 4 and 5] [KNIME] [Kho Figure 1] [Pach Figure 1]
2. **Path 5:** type 2 code entered by a physician on 2 or more distinct dates. [PheKB Algorithm 7]
   [Kho text] [Pach text]
3. **C1:** visits on 2 or more distinct dates. [PheKB Algorithm 12]

Everything else is "ever". There are no time windows, no order between diagnosis, lab and
medication, and no rule about a patient's latest result. Medication dates are order or prescription
dates [PheKB §2.1]. [Kho]: each site used as many years of data as it had.

## 6. Ambiguities

These proposals were made before looking at the data. The decisions are in
[emerge_mapping.md](emerge_mapping.md#decisions-on-the-ambiguities). The default is to follow the PheKB pseudocode,
because it is the only complete specification and the authors' executable version agrees with it.

| # | Issue | Proposal |
| --- | --- | --- |
| A1 | **Case glucose cut-offs differ at the boundary**, even inside [PheKB] (tables above): random > 200 or ≥ 200, fasting > 125 or ≥ 125 | Use ≥ 200 and ≥ 125, as in the pseudocode, [KNIME] and [OMOP]. Report how many patients the stricter reading changes |
| A2 | **Control random glucose** is "> 110" in [PheKB §2.2] and ≥ 110 everywhere else | Use ≥ 110 |
| A3 | **Insulin before the type 2 medication.** The pseudocode, both papers' flowcharts and [KNIME] return "unknown". The prose is looser: [Kho] "required cases with a T2D diagnosis code to have either an abnormal laboratory test or a prescription for a T2D medication", and [Pach] has a similar sentence. Read alone, those would include these patients | Follow the pseudocode. Report how many patients this affects, since it could matter here |
| A4 | **"Physician entered" (path 5)** means encounter or problem-list diagnoses, not billing codes [PheKB §2.1]. [Pach] also describes medical history diagnoses, enterable by a nurse, as part of the general diagnosis data. [OMOP] counts 2 records rather than 2 distinct dates | Use distinct dates. Whether this data records who entered a diagnosis is a step 2 question |
| A5 | **"In-person clinician visit" (C1)** has no code list. [PheKB] says outpatient and "office", [Kho] says only "in-person", and [Dict] leaves the evidence to each site | Needs encounter data. Defined in emerge_mapping.md |
| A6 | **Adults only.** [Kho] "focused on a non-pregnant adult population" and the PheKB entry says "Age: Adult", but the pseudocode has no age or pregnancy rule, and no source read gives a cut-off age | Don't add an age rule. Report how many cases and controls are under 18 |
| A7 | **Which medication list.** The PheKB entry also attaches an "UPDATED list of DM meds" (`DMmeds_BMJpaper1.docx`). It adds classes missing from the original, including SGLT2 inhibitors and more GLP-1 drugs, and more insulin products. The original list stops at 2011 | Use the original list, because that is what was validated. Report who has only a newer drug |
| A8 | **The updated ICD list** (`DM_ICD_diagnosis_codes.xlsx`) adds ICD-10 and doesn't repeat the 250.10 and 250.12 exception | Use the original list |
| A9 | **Insulin supplies.** [Dict] counts "any insulin supply" as a type 1 drug, but [PheKB Table 5] lists only insulin and pramlintide | Follow Table 5. Supplies matter only for controls |
| A10 | **Appendix table numbers.** [Kho] cites supplementary tables 1 and 2 for control diagnoses and medications, but the appendix has them as Tables 3 and 1, and it has no insulin or supply codes | Use [PheKB Tables 5, 8 and 9] |

**A local variation, for context.** One site in [Kho] used all diabetes codes, because it billed
250.00 for both type 1 and type 2. Published sites adapted the algorithm too.

## 7. What couldn't be read or verified

- **The live PheKB site**, as explained in section 1.
- **The sample SQL and data dictionary at the Vanderbilt link in [Kho].** Not tried. The PheKB
  attachments cover the same ground.
- **The concept codes in [OMOP].** They are OMOP ids, not looked up, so nothing here depends on what
  they mean. That includes the diagnosis-source filter in path 5 (`38000245`).
- **Some published RxNorm codes are retired or oddly labelled.** Codes are copied as published. In
  RxNav (2026-12-28), 217360 and 5856 are no longer current, 217360 was a brand name rather than an
  ingredient, and none of the 12 meter and sensor codes is current. At least two codes in the insulin
  syringe list, 847187 and 847417, are insulin products, not empty syringes.
- **No official SNOMED version of this algorithm was found.** The sources use ICD-9. A **different**
  2025 algorithm on PheKB, ["Type 2 Diabetes (T2D)"](https://web.archive.org/web/20260412061248/https://phekb.org/sites/phenotype/files/Type%202%20Diabetes.pdf),
  modifies the Northwestern one and lists SNOMED codes: type 1 46635009, type 2 44054006, prediabetes
  714628002, gestational 11687002, drug-induced 5368009, glycosuria 45154002. It can support the
  step 3 mapping, but its rules differ (for example fasting ≥ 126, age 25 and over, and one visit for
  controls), so it isn't a source for the rules.

## 8. Published validation

Chart review, counted from [Kho Table 3]:

| Site | Cases confirmed | Controls confirmed |
| --- | --- | --- |
| Northwestern | 56 of 57 | 43 of 43 |
| Vanderbilt | 50 of 50 | 50 of 50 |
| Marshfield | 99 of 100 | 49 of 50 |

These figures are for real records at those sites. They say nothing about how the algorithm performs
on synthetic data or after translation to other codes.
