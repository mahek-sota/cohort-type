# Decisions

Non-obvious choices, recorded in the step where they were made.

## Step 1: Scaffold

- **The canonical data is a file set, not a seed.** The CSVs behind the first article reproduce
  every published count, but their run metadata records seed `1789766283574`, not 42. The same
  jar records `42` when given `-s 42`, and a pinned seed-42 run produced a different population
  (1,146 patients, counts 75/94/462/47/128, overlap 13). Since the goal is to reproduce the
  article's numbers, the original files are canonical and pinned by SHA-256. See `data/README.md`.
- **Only three CSVs are copied.** Those three are the only tables in scope, 151 MB of the 818 MB
  export.
- **The frontend is scaffolded now.** The plan has no separate frontend scaffold step, and the
  Makefile has to run both apps from the start.
- **`/health` exists before the real API.** It gives the frontend something to call, which proves
  the dev proxy works before step 3.
- **The frontend calls `/api/*` and Vite strips the prefix.** Backend routes stay as the plan names
  them, and there is no CORS setup to maintain.
- **The backend uses port 8010, not 8000.** Port 8000 is often taken by other local services. When
  it was, the proxy got a healthy-looking response from the wrong app. The proxy targets
  `127.0.0.1` directly because `localhost` can resolve to a different listener over IPv6.

## Step 2: Cohort logic

- **Two judgments were added to the planned four.** The text search for "type 2 diabetes"
  (definition 2) matches exactly four complication codes and not the diagnosis, whose description
  reads "Diabetes mellitus type 2". `include_complications` alone can't express that, so
  `include_diagnosis` and `include_other_complications` are explicit. The second covers two
  complications the text search misses, one of them spelled "type II".
- **Presets stay faithful to the first article.** Definition 2 keeps `include_diagnosis` off even
  though that probably wasn't the search's intent. Its count stays 115 and its rationale states the
  gap, so the comparison with the article still holds.
- **Code groups instead of stored text patterns.** A pattern hides what it matches, which is how
  this gap went unnoticed. A test requires the listed codes to equal the "diabet" codes in the data.
- **The 14-patient overlap is largely a result of definition 2's wording.** With the diagnosis and
  all complications, the coded cohort is 169 patients and contains all 41 high-HbA1c patients. A
  test keeps this fact visible.
- **`both` means either source.** This matches definition 5.
- **Inapplicable judgments are rejected.** A codes-only definition can't carry a threshold, so no
  definition appears to rely on evidence it ignores. The builder has to omit those fields.
- **Tables in memory, not views over the CSVs.** The explorer reruns queries on every toggle, and
  rescanning a 150 MB file each time would be too slow. Loading takes under a second.
- **`source_line` is the row identifier.** Condition and observation rows have no primary key. The
  CSV line number is stable for the pinned files and lets a reader find the exact row. It was
  checked against every row of all three files.
- **Everything is read as text, then dates are typed.** Type inference could turn SNOMED codes into
  integers, and `VALUE` mixes numbers with free text. `TRY_CAST` matches the first article's
  `to_numeric(errors="coerce")`.
- **Data tests skip when the CSVs are absent.** The data is gitignored, so a fresh clone can't run
  them. `make data-check` confirms the data is present and unchanged.

## Step 3: API

- **`GET /patients/{id}/evidence` takes the judgments as query parameters.** A patient's qualifying
  rows depend on the definition, so the route needs them. This keeps it a plain GET with no server
  session.
- **A patient outside the cohort returns 200 with no evidence.** That is a valid answer: nothing
  qualifies them under this definition. Only an unknown patient id returns 404.
- **`POST /cohort` returns ids and row counts, not the evidence.** The patient list needs only
  these, and the evidence panel fetches rows for one patient on click.
- **Each request gets its own DuckDB cursor.** FastAPI runs sync handlers on a thread pool, and a
  single shared connection isn't safe across threads.
- **`GET /agent-runs` returns `available: false` before step 4.** The app has to work without saved
  results, so a missing file isn't an error.

## Step 4: Agents

- **`make dev` never calls an LLM, and no key is needed to run it.** The agents are a separate optional
  command, and the app reads the committed results. A test confirms that importing the API loads
  neither the SDK nor the agent code. Live mode, added later, is a separate opt-in.
- **A thin wrapper replaces the earlier "no abstraction" rule.** `llm.py` translates requests and
  responses for Anthropic and Ollama, and all agent logic and tools are shared.
- **Ollama calls use the standard library.** It's one JSON endpoint, so a client package would add a
  dependency for very little.
- **`AGENT_BACKEND` is an added setting.** `OLLAMA_MODEL` needs a default, but "neither configured"
  must also be detectable, so the default can't apply on its own. Setting `AGENT_BACKEND=ollama`
  opts in without naming a model. Without it, a key selects Anthropic and `OLLAMA_MODEL` selects
  Ollama, with Anthropic winning if both are set.
- **The default local model was chosen before any results existed.** `qwen2.5:7b-instruct` is small
  and supports tools. It isn't swapped to improve either agent's result.
- **Ollama's context is set explicitly.** Its default is small and it truncates silently, which would
  cut prompts or tool results with no error.
- **Saved results are only replaced by a run that produced answers.** Configuration errors, and runs
  where nothing answered, stop before saving.
- **Both agents get the same setup.** Same backend, model, turn limit, question, data, and a fresh
  conversation per run. A test checks the question and prompts are handled identically.
- **The naive prompt is an accurate schema and nothing else.** It is generated from the database, so
  it can't drift, and a test confirms it has no diabetes hints. It isn't told to be brief, so the
  agent is free to explain itself or flag ambiguity.
- **The naive tool is limited only for safety.** One SELECT at a time, no file access, 200 rows with
  a `truncated` flag. Errors go back to the model so it can correct its query.
- **The context agent's advantage comes from the tools, and that's disclosed.** Its preset rationales
  name the gaps found in step 2, so it starts with knowledge the naive agent has to discover.
- **Scoring is split between a model and fixed rules.** A model call extracts the numbers, because
  regex can't tell a headline number from one mentioned in passing, and each number is checked
  against the text. "Stated a definition" and "flagged ambiguity" are fixed phrase rules. A small
  local model got both wrong in testing, even when made to quote its evidence. The rules are blind
  to the agent, identical on both backends, and save what they matched. They are crude, so every
  saved answer is also read and disagreements are reported.
- **Reported numbers are checked against tool results.** A count no tool returned is flagged as
  invented. In one run the context agent made up four of five numbers, and neither the model scorer
  nor the phrase rules noticed.
- **The answer review sits in the saved results, and `make agents` drops it.** It describes one
  specific run, so regenerating has to remove it. Review the new answers before committing them.
- **The review is labelled as unverified.** It hasn't been independently checked, and it says so
  wherever it appears.
- **Example transcripts are chosen by a fixed rule:** the lowest-numbered answered run for each agent.
- **Failed runs are kept and counted.** They aren't retried, beyond the SDK's normal retries on
  Anthropic, so the saved runs are the runs that happened.
- **No server-side model fallback.** A refused request is recorded as a failure, because a fallback
  would quietly mix models in a single-model comparison.
- **A stub client in tests isn't a provider abstraction.** `run_once` takes the Anthropic client as
  an argument, so tests can script responses. There is no interface in between.

## Step 5: Definition builder

- **The UI keeps a draft separate from the judgments it sends.** The API rejects inapplicable
  judgments, but switching from codes to labs and back shouldn't erase the user's choices. The draft
  keeps them, and `judgmentsFromDraft` sends only what applies.
- **"both" is labelled "Either" in the UI.** It means either source qualifies a patient, and "Both"
  would read as requiring both.
- **No count is shown when there isn't a valid one.** A dimmed old number beside a definition's name
  still pairs that definition with the wrong count, so the card shows a dash instead.
- **The preset highlight follows the judgments, not the last click.** Changing any control turns the
  title into "Custom definition" and removes the rationale, so a changed definition can't keep
  claiming a preset's name.
- **Slider range is 5.0 to 10.0.** It covers the prediabetes range through the data's maximum of 9.7.
- **No frontend test runner.** The plan's stack doesn't include one, so this step was checked by
  driving the page in a real browser.

## Step 6: Patient list and evidence panel

- **The evidence panel follows the definition.** It refetches when the judgments change, and says so
  when the selected patient no longer qualifies. Closing it silently would hide the most useful
  thing the app can show: the same patient counted under one definition and not another.
- **Results are keyed by patient and definition.** Rows from an earlier request can't appear under
  the current selection, even for a moment.
- **Paging happens in the browser, 20 per page.** `POST /cohort` already returns every id, and the
  largest preset is 474 patients, so server paging would add code without a benefit.
- **Short ids in the list, the full id in the panel.** Synthea's patient names are synthetic but look
  like real people's, and the id is what ties a patient to the CSV.
- **The panel scrolls to its top after its rows load.** Scrolling earlier fails on phones, because
  the page isn't tall enough until the rows arrive. It scrolls only when the patient changes, so
  moving a toggle never shifts the page.

## Data for a fresh clone

- **A small extract is committed so the app runs from a clone.** The full CSVs can't go in the repo,
  since `observations.csv` is over GitHub's file limit, and regenerating gives a different
  population. `data/extract/` holds only the rows the app reads, so counts match the article.
- **The full CSVs are used when present.** The extract is the fallback, not a separate mode.
- **The extract keeps each row's line number in the full CSV.** Evidence still points at the source
  file, and a test checks that the extract and the full data produce identical evidence.
- **`patients` keeps only `Id`.** The app reads nothing else, so names and addresses stay out of the
  repo, even though they are synthetic.
- **The agents refuse the extract.** It holds only diabetes rows, which would hand the naive agent
  the answer's shape. The fallback is skipped in code rather than left to the docs.

## Step 7: Agent comparison

- **The answer review is shown when present, and the script's numbers otherwise.** A regenerated run
  has no review, so the table then labels its rows as phrase rules instead of implying someone
  checked them.
- **The caveats sit beside the numbers.** The distribution alone makes 748 look like a real answer,
  so the review notes sit directly under the table, and the page names the backend, model, and run
  count.
- **The context example stays run 1, though it gives no count.** Transcripts are picked by a fixed
  rule, and half of the context runs behaved this way, so it's a fair sample.
- **Plain HTML bars, no chart library.** Each bar shows one number's share of runs, with every value
  labelled directly.

## UI pass

- **Three tabs replace one long page.** It ran to nearly five screens, and the count scrolled away
  once a patient was open.
- **Preset buttons show their counts.** The spread from 41 to 474 is the point of the project, and
  it was hidden behind five clicks.
- **Inapplicable settings are hidden, not greyed out.** A lab-only definition now shows no code
  choices.
- **Plain language first, source detail second.** Visitors see "Diagnosis records" and "HbA1c
  result". Dates and CSV line numbers stay visible in smaller text, because traceability is the
  purpose of the panel.
- **The count stays pinned on phones.** This removes the earlier limitation where it scrolled away
  while changing settings.
- **Review notes are collapsed but labelled "What these numbers leave out".** They are still one
  click from the table, so collapsing them doesn't hide the caveats.
- **The visual design is editorial, not a dashboard template.** A warm paper background, deep ink
  header, and a serif for headlines and key numbers suit a project tied to an article. Fonts are
  bundled with the app, so nothing loads from a third party.
- **Preset rows double as a bar chart.** Each bar is scaled to the largest count, so the spread reads
  as a picture before anyone clicks.

## Decoding the agents' answers

- **The agents tab shows what each answer decided, not only that it differed.** On its own the
  section was a static report that didn't connect to the app. Each answer now opens in the builder,
  which ties the two halves of the project together.
- **A match on the number isn't proof.** Two definitions can share a count by chance, so tests compare
  the builder's patient set with the patients returned by the agent's own SQL.
- **The decoding is stored with the answer review.** It's specific to one run, so `make agents` drops
  it and the tab falls back to plain results.
- **The agent is called "SQL agent" in the app.** "Naive" reads as a judgment to a visitor. The code
  and data keep `naive`.
- **The banner disappears once a setting changes.** It only claims "these are the agent's decisions"
  while that is true.

## Replay of saved runs

- **Replay is labelled as saved runs.** It looks like a chat, so the label states it isn't a live
  model. That keeps it honest for anyone who hasn't read the README.
- **Each run's button shows the number it returned.** All 20 runs are available, including the
  failures and non-answers, so the replay can't become a curated highlight reel.
- **Replay respects the reduced-motion setting.** Those visitors see the finished run at once.

## Live mode with decoding

- **The rule changed from "never calls an LLM" to "never requires one".** Live questions were added
  at the user's request, and `make dev` behaves exactly as before.
- **Live mode needs an explicit switch, not just a configured backend.** A stray API key must not
  quietly open a paid endpoint, so only `make live` sets `LIVE_MODE=on`.
- **Live mode needs the full CSVs.** The extract holds only diabetes rows, which would rig what the
  SQL agent finds.
- **Decoding compares patients, not counts.** It reruns the agent's query so it returns patients, and
  looks for a definition with exactly that set among all 831 the builder can express.
- **Unsupported queries report no match instead of guessing.** Rewriting SQL safely is hard, so it
  only handles the plain shape agents usually write.
- **The most inclusive setting wins a tie.** Some settings select identical patients, because one
  group can sit inside another, and the broadest describes what a search really covered.
- **An empty result never matches.** A query that found nobody isn't the same decision as a definition
  that happens to select nobody.
- **Live answers aren't scored.** Scoring would double the wait, and the decoding is the useful part.

## Part 3, step 1: Confirmation data check

- **"Different dates" means different calendar dates.** Same-day repeats in the data are about 12
  hours apart, and a same-day repeat isn't independent confirmation, so the timestamp would be the
  wrong grain.
- **"Later result below 6.5" means dated after the first qualifying result.** It describes what the
  record shows next, not whether the patient is a case.
- **The check reuses the app's qualifying test.** `TRY_CAST(VALUE AS DOUBLE) >= 6.5`, so the script
  and the cohort can't disagree on which rows qualify. Every value is numeric, so the cast drops
  nothing.
- **The script imports the app's loader.** It runs on the full CSVs or the extract with identical
  output, since the extract keeps every HbA1c row.

## Part 3, step 2: Confirmation judgment

- **Off is `None`, not a string.** It works like `hba1c_threshold`: a judgment that isn't set. Every
  preset's `model_dump(exclude_none=True)` is unchanged, so the agents' `list_presets` output, the
  saved runs, and the decoder's 831 candidates stay exactly as they were. A test checks this.
- **The agents' tool schema doesn't offer confirmation.** It's a hand-written copy of the
  judgments, and adding a field would change the setup a rerun gets compared against. The context
  agent can't ask for a confirmed cohort, and the decoder never proposes one.
- **Confirmation applies to the HbA1c source only.** Under `both`, a code still qualifies a patient
  on its own, so `both` with confirmation is codes OR confirmed labs (115 + confirmed = 138).
- **The window is "two qualifying dates at most N days apart", inclusive, in calendar days.** Only
  neighbouring dates need comparing, because the closest pair is always adjacent once sorted.
- **Evidence lists every qualifying row of a confirmed patient, not just the confirming pair.**
  This keeps `Evidence` unchanged and shows the full record. With a window, the pair is visible
  from the dates. Patients who aren't confirmed get no evidence, as before.
- **Counts are checked against a second implementation.** A test restates the rule in plain Python
  over the raw rows and compares patient sets across thresholds and windows, so the SQL isn't only
  checked against numbers it produced itself.
- **Constructed data covers the cases the real data lacks.** `tiny_db` in conftest builds a small
  database in the app's schema. It covers same-day pairs, calendar days versus hours, and window
  edges.

## Part 3, step 3: Case tiers

- **The rules are one dict, `CASE_TIERS` in `tiers.py`, applied by a small generic matcher.** Each
  patient is reduced to two facts: has a diabetes code, and how many distinct dates have a
  qualifying HbA1c. Each rule is a range over those facts. There's no tier-specific SQL: the rows
  come from the cohort builder, so a tier's evidence matches what the explorer shows.
- **"Not a case" is a rule, not a fallback.** A test checks that every combination of the two facts
  matches exactly one tier. A fallback would quietly absorb any gap in the rules. Breaking a rule on
  purpose showed that only this test catches an overlap, because the first matching tier wins.
- **"Exactly one qualifying HbA1c" means one qualifying date.** Two results on the same day count
  once, the same as the confirmation rule in step 2. So two same-day results with no code are
  probable, not confirmed.
- **A diabetes code means diagnosis or either complication group, never prediabetes.** A
  prediabetes code adds nothing, so prediabetes-only patients are "not a case". A patient with
  prediabetes and one high result would be probable through the lab rule, and that case doesn't
  occur in the data.
- **The threshold is fixed at 6.5 and the tiers take no parameters.** The tiers are a fixed
  reference classification, not another definition to tune. The rule texts state 6.5, and a test
  keeps them in step with `hba1c_threshold`.
- **A patient matches every rule in their tier that applies.** For example, 35 confirmed patients
  match both confirmed rules. This shows that tiers don't depend on one rule alone.
- **`GET /tiers` lists every patient, `GET /tiers/patients/{id}` returns the rows.** This follows
  the existing cohort/evidence split. The list includes the 984 non-cases (165 KB in total), so the
  panel can open any tier.
- **`TypedDict` comes from `typing_extensions`.** Pydantic requires that on Python 3.11, and it's
  already a pydantic dependency, so nothing new is installed.

## Part 3, step 4: Confirmation switch and Case tiers panel

- **The builder has the switch but no window control.** Step 2 showed the window count jumps from
  18 to 32 between 365 and 371 days because of Synthea's weekly step. A slider would invite readers
  to tune that artefact. The window stays available in the API.
- **`hba1c_confirmation` is sent only when the switch is on.** An unchanged definition then matches
  the presets and saved agent answers, so the preset highlight and the "these are the agent's
  decisions" banner work as before. Turning the switch on reads as "Custom definition".
- **The help text follows the switch.** "One result at this level qualifies a patient" would be
  false with it on. Under "Either one" the switch also says diagnosis records still count alone.
- **Case tiers get their own tab.** Click-through needs a patient list and a records panel side by
  side, which wouldn't fit beside the count. The tab states that tiers are a fixed classification,
  separate from the definition being built.
- **`EvidencePanel` takes a loader instead of judgments.** Both tabs share one timeline, and the
  panel keeps its earlier behaviour: results are keyed, it scrolls once, and stale rows are hidden.
  The loader sits in a ref, so a new function on each render doesn't refetch.
- **Tier rule texts use plain words** ("at or above 6.5%"), matching the builder. The texts come from
  the backend dict, so the panel and the API can't describe the rules differently.
- **The tab row scrolls sideways on narrow screens.** Four tabs need about 380 px at the small gap,
  more than a 375 px phone has. Scrolling the row keeps every label whole and the page from widening.
- **Checked in a real browser, as in earlier frontend steps:** preset counts unchanged. The switch
  gives 41 → 35 for HbA1c and 142 → 138 for "Either", and back again. Confirmed evidence shows two or
  more dates. Each tier opens a patient with the right rule and rows. No console errors.

## Part 3, step 5: Article results

- **One script produces both result files.** `scripts/part3_results.py` gets counts from
  `build_cohort` and `build_tiers`, so the article's numbers are the numbers the app shows, not a
  second implementation that could drift.
- **The testing comparison uses per-person-years inside Synthea's export window.** It counts coded
  patients, only the time each was alive in 2016-09-18 to 2026-09-18, and only those observed for
  at least a year, since a short span turns one test into a high yearly rate. Medians are reported
  both with and without untested patients, because the comparison study's inclusion rules aren't
  identical.
- **One real-world source, confirmed from the paper itself.** Imai et al. 2021 (1.6 tests a year)
  was read on PMC. A US study found in search couldn't be read, so it isn't cited. The ADA wording
  comes only from secondary summaries, and both result files say so.
- **The caveat is about timing, not volume.** The median yearly rate matches the study (1.6), so
  "Synthea tests too much" would be wrong at the median. The defensible point is the spread (upper
  quartile 4.2 vs 2.2) and the weekly and 53-week spacing.
- **Drop-out reasons are derived from the data, not labelled by hand.**
- **`part3_article_brief.md` is hand-written for drafting in Claude on the web.** It points each
  figure at the generated file it comes from, and every figure was checked against those files
  with a script. If a script is rerun, the generated files win. It also records sourcing status,
  including a superseded preliminary figure (1.4 tests a year), so it can't leak into the article.

## Part 3, step 6: README

- **The testing caveat needs the full CSVs, and the extract stays `Id`-only.** I found this by
  running the scripts on the extract before claiming they matched. Person-years need birth and
  death dates, and adding them to the committed extract would reverse the "keep only `Id`"
  decision for one caveat. On the extract, the script writes `part3_results.md` identically and
  skips the caveat with a message. The README says which file needs which data.
- **The README describes the tiers as fixed rules and states the window is API-only**, with the
  reason. A reader who finds `confirmation_window_days` in the code then knows why the builder
  leaves it out.
- **The testing limitation leads with the matching median.** Saying synthetic patients are simply
  "tested more" would be wrong at the median, so it names what differs: the spread and the regular
  spacing.

## Part 3: Article screenshots

- **Check everything, then save everything.** `scripts/capture_part3_screens.py` captures into a
  temporary folder and moves the files only if every check passed, so a mismatch never leaves a mix
  of old and new images.
- **The "lowest patient id" picks come from the API.** The page is then checked against them, so
  the screenshot can't just confirm whatever the page happens to show.
- **Shots 1 and 2 and the GIF share one clip.** Turning the switch on removes the preset rationale
  and shortens the page. On the first run, that silently cut the GIF to its first 1.5 seconds,
  because ffmpeg stops at a frame of a different size. The capture browser now pads the page bottom
  (an injected style, not an app change) and scrolls to the top after each click, because the
  sticky count card is drawn wherever the scroll left it. The script also checks frame sizes and
  the GIF's length.
- **The GIF is built from 2× screenshots, not a video.** It's cropped and as sharp as the PNGs,
  and each frame lasts as long as it was on screen, so the 1.5-second holds are real.
- **Playwright is pinned to 1.64.1.** That version matches the installed Chromium build, which
  avoids a browser download. It's the same version `record_gif.py` resolved to.

## Part 4, step 1: Reading the published algorithm

- **The PheKB specification is the reference version.** It's the only source with pseudocode for
  every path, the insulin codes and the supply codes. The two papers are used to confirm it and to
  show where the wording differs.
- **PheKB was read through Internet Archive copies.** The live site's certificate couldn't be
  verified, and I didn't switch the check off. The specification PDF is identical in the 2013 and
  2026 snapshots.
- **Ambiguities are listed with proposals, not settled.** `docs/emerge_t2dm.md` section 6 has ten.
  Step 3 decides them, before any case counts exist, so the results can't influence the choice.
- **A newer PheKB algorithm isn't used for rules.** It's a modified 2025 version with different
  thresholds. It's noted only because it publishes SNOMED codes for the same conditions.

## Part 4, step 2: Medications

- **`medications.csv` comes from the original export, checked three ways.** The export's other three
  files match the pinned hashes and its run id matches the metadata. Every medication row belongs to
  a pinned patient, and to an encounter for that patient in the same export.
- **The agents still get three tables.** The naive agent's prompt describes every loaded table, so
  loading medications would change its prompt and make new runs incomparable with the saved ones.
  `AGENT_TABLES` fixes the list, and a test checks it.
- **The extract keeps all four diabetes drugs, not just those on the published list.** Liraglutide
  isn't on the 2011 list, but step 5 needs it to say who is on any diabetes medication. The reason
  columns are kept because they show why a drug was prescribed.
- **Glucose rows aren't in the extract yet.** Nothing reads them until step 4. Step 3's mapping
  decides which lab and condition rows to add.
- **The data check needs the whole export.** It looks at encounters, devices and supplies, which the
  project doesn't copy, so it takes an `--export` path and stops if the pinned hashes don't match.
- **The glucose cut-off was proposed before anyone saw the values.** Step 1 proposed >= 200. This
  check then found glucose stops at exactly 200, so that choice can matter for one patient. The
  proposal stays, and the results will report both readings.

## Part 4, step 3: Translation

`docs/emerge_mapping.md` has every mapping, its rationale and the numbered deviations. The choices
that were real judgments:

- **All ten ambiguities follow the step 1 proposals**, and the mapping was fixed before anything was
  counted.
- **Complication codes count as type 2 diagnoses.** The published 250.x0 and 250.x2 include the
  complication categories, so using only 44054006 would tighten the rule.
- **The kidney code with no diabetes type counts as type 2.** ICD-9-CM defines those fifth digits as
  "type II or unspecified type". It's the most debatable mapping, so the results should show how many
  cases depend on it.
- **Insulin is matched by name.** The published insulin codes don't include RxNorm's current
  ingredients for the insulins here. A literal code match would find no insulin users at all.
- **Test strips and lancets aren't mapped, and `supplies.csv` wasn't added.** Neither is on the
  published list. Every patient with them also has a meter, so it changes nobody's result.
- **Screening procedures aren't used for V77.1.** They're prenatal urine tests stored as procedures.
  Swapping a procedure in for a diagnosis code would be my rule, not theirs.
- **Two encounter types are removed from the visit classes.** 932 telemedicine consultations are
  classed "ambulatory", and 148 death certifications "wellness".
- **The extract keeps each patient's first two visit dates, not every visit.** The rule needs only
  two, and all 60,218 qualifying visits would add several MB.

## Part 4, step 4: The evaluator

- **The rules are data, as in `CASE_TIERS`.** `CASE_PATHS`, `CONTROL_CRITERIA` and the two cut-off
  tables in `emerge.py` hold every rule. The evaluator reduces a patient to the counts and first
  dates in `Facts`, then checks the rules against those.
- **Paths aren't tried in priority order.** The published paths can't overlap, and a test checks that
  over every combination of facts, so the order can't affect who lands where.
- **Dates are compared as calendar dates, not times.** The published rule compares dates. Metformin
  at 08:00 and insulin at 20:00 on one day is the same date, so it isn't "before".
- **Evidence is the rows that decided the result.** A case shows only what its path used. A control
  shows two visits and every glucose and HbA1c result. "Neither" shows what blocked it from being a
  control. Something missing has no row to show, so it's listed in `failed_controls` instead.
- **Every matching prescription is returned, not just the first.** That keeps the evidence complete,
  but one patient has 641 rows, so the frontend will need to condense them.
- **Family history is a fact that is always 0.** The rule stays in place and tested, rather than
  being left out because the data can't trigger it.
- **The extract and the evaluator share one visit query**, so they can't drift apart.

## Part 4, step 5: The comparison

- **Every count comes from the app's code, and the main findings have asserts.** If the data or
  rules change, `scripts/part4_results.py` fails instead of printing an outdated sentence.
- **"Only because of a medication" is answered two ways:** patients with no type 2 code who are found
  through a drug (0), and cases that stop being cases when every prescription is removed (75). Giving
  only one would mislead.
- **"On a diabetes medication now" means at the latest HbA1c test.** Some patients have died, and
  their open prescriptions have no stop date, so "open today" would be a weaker definition. It counts
  liraglutide too, although the algorithm doesn't.
- **Patients whose latest result is still high are reported alongside the 18.** Without them, "18 of
  18 were treated" has nothing to compare against.
- **Alternative readings are reported, not adopted.** They reuse the evaluator with changed input
  rows. The headline stays at 115.
- **The script needs the full CSVs**, because ages need birth dates.

## Part 4, step 6: The "Published algorithm" tab

- **It follows the Case tiers layout:** three counts, the rules behind the selected one, a patient
  list and the shared evidence panel. The rules work as filters, for case paths and for the control
  requirements that "neither" patients fail.
- **Repeats of the same code are folded in this tab only.** The panel shows each code's first two
  rows and a link for the rest, and the total still counts them all. The first rows are the ones the
  date rules use. The other tabs show every row, as before.
- **"Neither" patients list the requirements they fail.** Many have no record to show, because what's
  missing decided it, and the panel says so.
- **The 54 coded patients who aren't cases are labelled** "Has a type 2 code, but fits no case path".
- **Path 4 and family history stay on screen with 0 patients.** Hiding them would hide what this data
  can't test.

## Part 4, step 7: Article brief

- **The brief is hand-written, and `scripts/check_part4_brief.py` checks it.** Each claim is paired
  with the exact text that supports it. The script also fails on any number it wasn't told about, so
  a new figure can't be added unchecked. It checks numbers, not whether the wording around them is
  fair.
- **Patient examples are checked against the app's own results**, because no generated file lists
  them.
- **Two clinical statements are marked as unsourced:** that an HbA1c below 4.0% is unusually low, and
  that insulin isn't a usual treatment for prediabetes. They need a citation before publishing.
- **The brief leads with "stricter", not "agrees".** The overlap with the coded cohort is close to
  automatic, so presenting it as validation would mislead.

## Part 4, step 8: README

- **The translation caveats sit next to the results**, not only under Limitations, so nobody reads
  115 as the original algorithm's answer.
- **"Medications aren't considered" now applies to the builder only.** The published algorithm uses
  them, but the presets and tiers are unchanged.

## Part 4: Screenshots

- **They're captured by a script that reuses part 3's helpers.** It checks what's on screen before
  each shot and saves nothing if any check fails.
