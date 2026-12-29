# Cohort Definition Explorer

How many diabetics are in a dataset? It depends on decisions nobody writes down. This app turns
those decisions into explicit judgments: build a definition, watch the count change live, and see
exactly which rows qualified each patient.

It follows up [Counting Diabetics](https://medium.com/@maheksota56/how-many-diabetics-are-in-this-dataset-somewhere-between-41-and-474-816cb283baed) and [its implementation](https://github.com/mahek-sota/counting-diabetes), which counted the same synthetic
population five defensible ways and got answers from 41 to 474. It also compares a naive LLM agent
with a context-aware one on the question "How many diabetics are in this dataset?" A third part adds
a rule requiring a repeat HbA1c result, and sorts every patient into confirmed, probable, or not a
case. A fourth part runs a published phenotype algorithm on the same patients and compares it with
these definitions.

Write-up: [I asked an AI how many diabetics were in my dataset. It made the same mistake I did](https://medium.com/@maheksota56/i-asked-an-ai-how-many-diabetics-were-in-my-dataset-it-made-the-same-mistake-i-did-110df6799c5e)

## Run the app

No API keys are needed. `make dev` never calls an LLM, and the agent comparison is read from saved
results.

You need [uv](https://docs.astral.sh/uv/) and Node 20+. The data is included: `data/extract/` holds
the rows the app reads, so the counts match the first article.

```bash
make install
make dev
```

Then open <http://localhost:5173>. The API runs on port 8010.

## Ask a model live (optional)

`make dev` shows saved results only. To add an "Ask it yourself" box, run:

```bash
make live
```

You type a question and an agent answers from the data. The app then recovers the patients behind
the agent's query, and compares them with every combination of settings the builder can express. If
one matches exactly, you can open it in the builder. It also flags answers that counted records
instead of patients, and answers that used no tool.

This needs Ollama running with the model pulled (see below), or a backend set in `.env`, plus the
full Synthea CSVs. It is meant for your own machine, so don't expose it publicly. Answers vary, and
the model can be wrong.

[TESTING.md](TESTING.md) has sample prompts to try, including traps the app should flag.

## Regenerate the agent results (optional)

This is only for re-running the comparison. It replaces `data/agent_runs.json` and
`article_assets/`, which are committed so the results are available without running anything. The
current results came from Ollama with `qwen2.5:7b-instruct`, as recorded in those files.

This needs the full Synthea CSVs in `data/synthea/csv/`, because the agents explore all the data and
the extract holds only the rows the app reads. [data/README.md](data/README.md) explains how to get them.

Copy `.env.example` to `.env` and pick one option.

**Option 1: a local Ollama model.** Free, with no account.

```bash
ollama pull qwen2.5:7b-instruct
```

```bash
# .env
AGENT_BACKEND=ollama
# OLLAMA_MODEL=another-model-with-tool-support
```

**Option 2: the Anthropic API.** Needs a key with credit.

```bash
# .env
ANTHROPIC_API_KEY=your-key
```

Then run it:

```bash
make agents          # 10 runs per agent
make agents RUNS=1   # a quick test
```

If both options are configured, Anthropic is used unless `AGENT_BACKEND=ollama` is set. With neither
configured, the command explains these options and exits.

A new run drops the saved answer review and decoding, so the tab falls back to plain results. Read
the new answers before committing them.

## Results

### Definitions

The population has 1,153 synthetic patients.

| Definition | Patients | % of population |
|---|---|---:|
| 1. Exact SNOMED 44054006 | 74 | 6.4% |
| 2. Description mentions "type 2 diabetes" | 115 | 10.0% |
| 3. Description mentions "diabet" | 474 | 41.1% |
| 4. Any HbA1c at or above 6.5 | 41 | 3.6% |
| 5. Definition 2 or definition 4 | 142 | 12.3% |

Making the judgments explicit changed how these numbers read:

- **Definition 2 doesn't include the diagnosis.** That code's description reads "Diabetes mellitus
  type 2", so a search for "type 2 diabetes" finds four complication codes and misses the code
  itself. 37 of the 74 patients with SNOMED 44054006 are left out.
- **The 14-patient overlap between definitions 2 and 4 is mostly that wording gap.** With the
  diagnosis and all complications included, the coded cohort is 169 patients, and it contains all 41
  patients with a high HbA1c.
- **The real disagreement runs one way.** 128 of those 169 coded patients never reach 6.5, but no
  patient reaches 6.5 without a code.
- **Prediabetes drives the top of the range.** 305 of the 474 patients in definition 3 have only
  that code.

### Confirmation and case tiers

One HbA1c at or above 6.5% usually isn't enough to call someone a case. Diagnosis normally needs a
repeat result. Two additions make that judgment explicit:

- **"Require a repeat result"** is a switch under the HbA1c slider. It counts a patient only if
  they have qualifying results on two different calendar dates, and their evidence then shows every
  qualifying result. Under "Either one", it applies only to the lab source, so diagnosis records
  still count on their own. The API also accepts a window (`confirmation_window_days`). The builder
  leaves it out for the reason given below.
- **The "Case tiers" tab** classifies every patient with fixed rules, written as data in
  `CASE_TIERS` (`backend/src/phenoctx/tiers.py`). Click a tier to see its patients, and a patient to
  see the rule and rows that put them there.
  - **Confirmed:** two qualifying HbA1c results on different dates, or a diabetes diagnosis or
    complication code plus at least one qualifying result.
  - **Probable:** a diabetes code with no qualifying result, or one qualifying date and no code.
  - **Not a case:** everything else, including patients whose only code is prediabetes.

| Definition | Confirmation off | Confirmation on |
|---|---:|---:|
| 4. Any HbA1c at or above 6.5 | 41 | 35 |
| 5. Definition 2 or definition 4 | 142 | 138 |

| Tier | Patients | % of population |
|---|---:|---:|
| Confirmed | 41 | 3.6% |
| Probable | 128 | 11.1% |
| Not a case | 984 | 85.3% |

- **Confirmation removes 6 patients, and none of them changes tier.** 5 had a later result below
  6.5, and 1 had only one HbA1c ever. All 6 have a diabetes code, so "code plus a qualifying result"
  keeps them confirmed. In this data, confirmation changes a count but not a classification.
- **The probable tier is the one-way disagreement above.** All 128 have a code and never reach 6.5.
  26 were never tested, 36 peaked between 5.7 and 6.4, and 66 never went above 5.7.
- **A confirmation window would measure the simulator.** The median gap between the first two
  qualifying results is 371 days. Synthea advances in 7-day steps, so an annual visit lands 53
  weeks later. The lab cohort is 18 with a 365-day window and 32 with a 371-day window.

The full tables, including why each patient dropped out, are in
[article_assets/part3_results.md](article_assets/part3_results.md). The data check behind the rule is
in [article_assets/confirmation_check.md](article_assets/confirmation_check.md). Both are generated
by scripts in `scripts/`, listed under Development.

### The published algorithm

The definitions above are mine. The eMERGE type 2 diabetes algorithm was written by clinical
researchers and checked against patient charts, so the **"Published algorithm" tab** runs it on the
same patients. It has five ways to be a case, six requirements for a control, and leaves everyone
else as "neither". Click a path to see its patients, and a patient to see the records behind the
result.

| Result | Patients | % of population |
|---|---:|---:|
| Case | 115 | 10.0% |
| Control | 58 | 5.0% |
| Neither | 980 | 85.0% |

| Path | What it needs | Cases |
|---|---|---:|
| 1 | Type 2 code, and a type 2 medication started before insulin | 5 |
| 2 | Type 2 code and a type 2 medication, no insulin | 33 |
| 3 | Type 2 code and an abnormal lab, no diabetes medication | 19 |
| 4 | Type 2 medication and an abnormal lab, no type 2 code | 0 |
| 5 | Type 2 codes on two or more dates and insulin, no type 2 medication | 58 |

| My definition | Patients | Also a published case |
|---|---:|---:|
| 1. Exact SNOMED 44054006 | 74 | 64 |
| 2. Description mentions "type 2 diabetes" | 115 | 79 |
| 3. Description mentions "diabet" | 474 | 115 |
| 4. Any HbA1c at or above 6.5 | 41 | 40 |
| 5. Definition 2 or definition 4 | 142 | 105 |
| Coded cohort (diagnosis and all complications) | 169 | 115 |
| Confirmed tier | 41 | 40 |
| Probable tier | 128 | 75 |

- **It found nobody new.** All 115 cases are in the coded cohort of 169, and it leaves out the other
  54. The two use the same seven codes, so the overlap is close to automatic and doesn't validate
  either one.
- **Its largest group looks like a quirk of the synthetic data.** 51 of the 58 path 5 cases have no
  type 2 diagnosis code. They have complication codes, plus insulin prescribed for prediabetes.
- **Most cases depend on medications.** Every patient on a diabetes drug already has a type 2 code,
  so medications add no new people. Without them, 75 of the 115 would no longer be cases.
- **Medications help explain "ever" against "now".** 18 patients once had an HbA1c at or above 6.5
  but are below it on their latest test, and all 18 were on a diabetes drug at that test. Of the 23
  whose latest result is still high, 3 were. That's an association in simulated records.
- **"Neither" isn't "no diabetes".** 620 patients miss being controls only because they never had a
  glucose test.

**This is a translation, not the original.** The rules are as published, but the original uses ICD-9
codes and this data uses SNOMED, so the code mapping is mine. It was fixed before any cases were
counted.

- **One mapping matters most.** "Disorder of kidney due to diabetes" names no type. It counts as type
  2 because ICD-9 groups "type II or unspecified type". Without it there would be 97 cases.
- **Insulin is matched by name.** The published codes don't include RxNorm's current codes for the
  insulins here.
- **Where the published sources disagree, I follow the specification's pseudocode.** The other
  readings are reported but not adopted. One would matter: if a drug started on the same date as
  insulin counted as "before" it, there would be 124 cases.

The published rules are in [docs/emerge_t2dm.md](docs/emerge_t2dm.md), with sources, and the mapping
and every deviation are in [docs/emerge_mapping.md](docs/emerge_mapping.md). The full comparison is
in [article_assets/part4_results.md](article_assets/part4_results.md). The code is in
`backend/src/phenoctx/emerge.py`.

### Agents

Each agent ran 10 times on the same question, using the same local model.

| Out of 10 runs | Naive | Context-aware |
|---|---:|---:|
| Gave a valid patient count | 8 | 5 |
| Named the definition behind its count | 0 | 3 |
| Said the answer depends on the definition | 0 | 5 |
| Showed the count across definitions | 0 | 0 |
| Invented a number | 0 | 0 |

The naive agent gave one confident number every time and never said what it had counted. Most of
those numbers turn out to be hidden definitions, which the app's "What AI assumed" tab decodes:

| Answer | Runs | What it really counted |
|---|---:|---|
| 465 | 6 | Every diabetes-related code except the diagnosis, because a case-sensitive search skipped "Diabetes mellitus type 2" |
| 474 | 2 | All eight codes, including prediabetes |
| 748 | 2 | Records, not patients, so it isn't a valid count |

The tab also replays all 20 saved runs step by step. These are saved runs, not a live model.

For 465 and 474, a test confirms the builder's settings select exactly the same patients as the
agent's SQL. Opening 465 in the builder and switching on the diagnosis gives 474, so that one
accidental decision is visible in a single click.

**Where the context layer helped.** Every count it gave came from a real cohort, it avoided the
row-count error, and half of its runs said the question was ambiguous.

**Where it didn't help.**

- Half of its runs gave no count and asked the user instead.
- No run compared definitions, although its instructions said to, and none called `list_presets`.
- 2 of its 5 counts named no definition, which breaks its main rule.
- 8 tool calls failed validation, and it used about 2.4 times the input tokens.
- In an earlier run of this setup, one answer invented four of five numbers. The tools didn't prevent
  that, and a saved result can't rule it out.

The full comparison is in [article_assets/comparison.md](article_assets/comparison.md).

## Limitations

- **Synthetic data.** Synthea generates patients from disease models, so codes and labs agree more
  neatly than they would in real records. The one-way disagreement above may not hold elsewhere,
  and that's why confirmation moves no one between tiers here.
- **Synthetic patients are tested on a simulator's schedule.** The median yearly HbA1c rate for
  tested patients with a diabetes code is 1.6, the same as one Australian general-practice study.
  But the most-tested quarter gets about twice that study's rate, 23% of gaps between tests are
  exactly 7 days, and annual tests fall exactly 53 weeks apart. Real patients are tested less
  regularly, so confirmation results, and anything that depends on time between tests, may differ
  in real data. See
  [article_assets/testing_frequency_caveat.md](article_assets/testing_frequency_caveat.md), which is
  a caveat, not a finding. Some results also predate HbA1c's clinical use (53 rows before 1980).
- **One population.** Counts come from a single pinned run. [data/README.md](data/README.md) covers
  why it can't be regenerated exactly.
- **One small model, one question, 10 runs each.** These results say little about a stronger model.
  Treat them as an example, not a benchmark, and expect variation between runs.
- **The context agent starts with an advantage.** Its presets were written after studying this data,
  and their rationales name the gaps. A real context layer would take work to build.
- **Scoring is imperfect.** Phrase rules are crude, and the answer review and decoding haven't been
  independently checked. The transcripts are in `data/agent_runs.json`.
- **Decoding is deliberately cautious.** It handles a plain `SELECT` over one count, and reports no
  match for anything more complex. Some settings select identical patients, so it shows the most
  inclusive one.
- **Only the Ollama path has produced results.** The Anthropic path has been tested with fakes, and
  has not completed a real run.
- **The builder's definitions are simple.** Stop dates are ignored, confirmation means a repeat HbA1c
  only (not HbA1c plus a glucose test on the same day, which diagnosis also allows), and medications
  aren't considered. Only the published algorithm uses medications.
- **Nobody's true status is known.** There's no chart review here, so the comparison shows where the
  published algorithm and my definitions differ, not which is right. The algorithm's published
  accuracy comes from real records and doesn't carry over to this data or this translation.
- **This data can't test the whole algorithm.** It has no type 1 diabetes, no fasting glucose, no
  family history, and no record of who entered a diagnosis. So the type 1 exclusion removes nobody,
  and the control group may be too large because family history couldn't be checked.
- **Each diagnosis code is recorded once per patient.** Path 5 asks for type 2 codes on two dates, so
  here it needs two different codes. One patient with a type 2 diagnosis and 13 high HbA1c results is
  left out because a single dose of insulin in hospital put them on that path.
- **The published code lists are from 2011.** Newer diabetes drugs aren't on them. No patient here is
  on only a newer drug, but in current records it would matter.
- **The case tiers are one fixed rule set.** The threshold is 6.5% and the code groups are fixed.
  Changing them means editing `CASE_TIERS`.
- **The frontend has no automated tests.** It was checked in a browser.

## Next steps

- Active-as-of-date definitions, so a resolved condition stops counting.
- Reviewer approval of definitions before they can be used.
- Real EHR data, where messier records would test these judgments, including the confirmation rule.
- Confirmation by a different test on the same day (HbA1c plus fasting glucose).
- A clinician's review of the code mapping for the published algorithm.
- More runs across stronger models, and more than one question.

## Development

```bash
make test         # needs no key and no network
make lint
make data-check   # with the full CSVs: confirms they are the canonical population
make extract      # with the full CSVs: rebuilds data/extract/
```

The part 3 figures are regenerated by two scripts. Both give the same output from the extract
or the full CSVs, except the testing caveat, which needs birth and death dates and so needs the
full CSVs:

```bash
cd backend
uv run python ../scripts/confirmation_check.py   # article_assets/confirmation_check.md
uv run python ../scripts/part3_results.py        # part3_results.md, testing_frequency_caveat.md
```

The part 4 comparison needs the full CSVs, because it reports ages. The check on the article brief
runs on either:

```bash
cd backend
uv run python ../scripts/part4_results.py       # article_assets/part4_results.md
uv run python ../scripts/check_part4_brief.py   # checks part4_article_brief.md, writes nothing
uv run ../scripts/capture_part4_screens.py      # part4_screens/, with the app running
```

`scripts/emerge_data_check.py` wrote `article_assets/emerge_data_check.md`. It needs the whole
original export, so it can't be run from this repo alone.

Choices worth explaining are in [DECISIONS.md](DECISIONS.md), and surprises found along the way are
in [NOTES.md](NOTES.md).
