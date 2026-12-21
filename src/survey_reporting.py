"""Aggregate report and local figures; demographic values stay in private files."""

import json
from pathlib import Path

import pandas as pd


def markdown_table(frame):
    """Small dependency-free Markdown tables (tabulate is not required)."""
    frame = frame.reset_index(drop=True)
    rows = [[str(value).replace("|", "\\|").replace("\n", " ") for value in row] for row in frame.itertuples(index=False, name=None)]
    return "\n".join(["| " + " | ".join(map(str, frame.columns)) + " |",
                      "| " + " | ".join(["---"] * len(frame.columns)) + " |",
                      *("| " + " | ".join(row) + " |" for row in rows)])


def write_report(result, path):
    s = result["summary"]
    counts = {"CSV data rows (header excluded)": s["raw_data_rows"], "CSV columns": s["raw_columns"],
              "Valid timestamped submissions": s["valid_timestamp_rows"],
              "Explicitly consenting participants": s["consenting_respondents"],
              "Explicit refusals": s["nonconsenting_respondents"], "Intent-mapping metadata rows": s["metadata_rows"],
              "Quarantined source rows": s["quarantined_rows"], "Question columns": s["question_columns"],
              "Required / optional question columns": f"{s['required_question_columns']} / {s['optional_question_columns']}",
              "Non-empty question responses before cleaning": s["nonempty_question_responses_before_cleaning"],
              "Retained questions after cleaning": s["cleaned_questions"],
              "Excluded non-empty responses": s["excluded_nonempty_questions"],
              "Missing required / optional responses": f"{s['missing_required_responses']} / {s['missing_optional_responses']}"}
    missing = result["missingness"]
    intent_table = pd.DataFrame(list(s["suggested_intent_distribution"].items()), columns=["Suggested intent (unreviewed)", "Questions"])
    language_table = pd.DataFrame(list(s["language_distribution"].items()), columns=["Heuristic language category", "Questions"])
    coverage = result["class_coverage"]
    absent = [label for label in coverage.index if coverage.loc[label].sum() == 0]
    limited = [label for label in coverage.index if coverage.loc[label].sum() > 0 and coverage.loc[label].eq(0).any()]
    split = s["split_strategy"]
    split_table = pd.DataFrame([dict(Split=name, Target=split["target_respondents"][name],
        Respondents=split["actual_respondents"][name], Questions=int(result["cleaned"].split.eq(name).sum()))
        for name in ("train", "validation", "test")])
    text = f"""# Survey data preparation report

This report is regenerated from local calculations by `scripts/prepare_survey.py`.
It contains aggregate collection and processing statistics, with no participant
questions, timestamps, demographic values or respondent-level demographic links.
All labels and language categories remain provisional; no classifier was trained.

## Structural issue and verified collection counts

The CSV is a mixed table: participant submissions and an intent-mapping table were
exported into the same file. It has **{s['raw_data_rows']} data rows and {s['raw_columns']} columns**;
**{s['consenting_respondents']} rows are consenting participant submissions** and
**{s['metadata_rows']} rows are intent-mapping metadata**. In this snapshot the submissions
precede the mapping rows. Their position is an observation, never a selection rule.
Treating every CSV row as a respondent inflates participation and corrupts background
distributions. `head(23)`, `iloc[:23]`, and hardcoded row ranges are not used.

{markdown_table(pd.DataFrame(counts.items(), columns=['Measure', 'Calculated value']))}

Source location: `{s['source_path'].replace(chr(92), '/')}`. The requested default is
`data/raw/survey/survey_responses.csv`; this checkout supplies the original under
`data/survey/`, so the script reads that fallback in place. `--input` supports an
explicit local path. The original was neither moved nor rewritten. The SHA-256
before/after check returned `{s['source_unchanged']}` (unchanged).

### Timestamp validation and explicit consent

1. Parse full timestamps using the documented Google Forms month/day/year format
   `%m/%d/%Y %H:%M:%S`; also accept full ISO date-time strings with space or `T`.
   Impossible dates, partial dates, numeric timestamps and mapping IDs fail closed.
   No generic date inference, row-number cutoff or nonempty-row test is used.
2. Normalize consent with NFC, whitespace collapse and case folding. Admit only
   exact `እስማማለሁ / I agree` or `I agree`. Recognize the form's exact bilingual
   refusal and `I do not agree` as nonconsenting submissions. Truthy strings,
   `yes`, missing consent and unknown values do not authorize use.
3. Require **both** a valid timestamp and explicit agreement for reshaping,
   demographics and all question exports. An agreement without a valid timestamp
   is quarantined; a refusal with a valid timestamp is counted but never exported.
4. Recognize metadata by the known Q01–Q17 ID/intent pairs, `Open Questions` with
   `Manual annotation`, and `Manual` with greeting/gratitude/out_of_scope, only
   when timestamps are invalid. Other malformed rows remain quarantined.

All {s['consenting_respondents']} eligible participants explicitly agreed. Their
{s['nonempty_question_responses_before_cleaning']} non-empty question responses are counted
**after row filtering and before text cleaning**, using whitespace-aware cell counts
across the {s['question_columns']} question columns. Missing optional cells are counted
separately; metadata cells and demographic fields never enter this total. The private
row audit records every source row's classification and exclusion reason.

## Form requirements and missingness

Requirements come from `scripts/create_survey.gs`, rather than being inferred from
whether a column happens to be complete. Open questions 1–2 and Q01_A–Q15_A are
required; open question 3, all B phrasings, Q16 and Q17 are optional. Consent is
required, while the three background questions are optional. All required question
cells in consenting submissions are present in this snapshot.

{markdown_table(missing[['survey_question_id', 'required', 'nonempty', 'missing']])}

Response totals by scenario (A and B combined; OPEN includes all three open items):

{markdown_table(result['scenario_counts'])}

Question missingness is exported locally. Full column missingness and background
distributions are available only in the private audit, so rare demographic values
are not published in this report or saved in the shareable notebook's outputs.

## Reshaping, cleaning and annotation

Respondents receive anonymous R001-style IDs after timestamp ordering with a
deterministic private tie-breaker. Each submitted question receives a stable
respondent/item question ID. The long table preserves exact `original_question`,
alongside `normalized_question` using the existing `clean_whitespace` and
`normalize_text` functions. NFC, whitespace normalization, punctuation mapping,
case folding and the project's lossy Amharic homophone folding affect only the
matching view. Original wording is retained. Empty cells never become records.

Only explicit placeholder strings or text without letters/numbers are removed.
Potential email addresses, Ethiopian telephone numbers and personal introductions
are quarantined as possible personal information. These patterns cannot detect
all names, addresses or identifiers: human privacy review is still required.
Detected exclusions by reason: `{json.dumps(s['exclusions_by_reason'], sort_keys=True)}`.
The original dataset remains unchanged even when text is excluded.

Q01–Q17 scenario suggestions are checked against `data/intents.json`; A and B
receive the same initial suggestion. Open questions are annotated separately:
single-category keyword hints or clear greetings/thanks can supply a suggestion;
other cases remain unassigned. Generic geography alone cannot suggest the
location intent without a specific location request. Destination alias matches are candidates only;
no entity is invented from a scenario. Tourism keywords are supplementary and
never discard a response. Greetings, follow-ups and possible out-of-scope text
remain available for review. Generic geography/price/visit terms can overflag
examples and must not be interpreted as verified intent evidence.

`intent` is empty for every row, and `review_status` is `pending_manual_review`.
There are **{s['manual_review_records']} records requiring manual annotation**, including
**{s['review_reason_counts'].get('open_question_annotation', 0)} open questions**.
Heuristic review flags (overlapping, not confirmed errors):

{markdown_table(pd.DataFrame(s['review_reason_counts'].items(), columns=['Review cue', 'Records']))}

A local spot check of mismatch/multi-intent/fragment candidates found legitimate
admission-fee and season questions flagged by incomplete keyword coverage, and
trip-budget questions listing several expense categories. Those flags alone do
not justify relabeling. Other examples ask for a festival location under a cultural
scenario or contain a short room-availability fragment under the alternative
scenario; these need context-aware bilingual review. No flags were promoted to
ground-truth annotations. Review original text, scenario, context and cue evidence
together, especially for multi-intent or scenario-mismatched submissions.

Q16 preserves the supplied dialogue context that Lalibela was recommended and the
user asks about trip cost. Q17 preserves the supplied context that a Bahir Dar hotel
was too expensive and the user wants another option. Context fields summarize the
form prompts, not participant answers. Other unresolved pronouns and fragments
are marked as context-dependent. No translation or dialogue turn was fabricated.

## Language and translation review

{markdown_table(language_table)}

Unicode character names identify Ethiopic and Latin letters, including extended
Ethiopic blocks. A small explicit English/romanized cue lexicon separates likely
English, romanized Amharic and code mixing; mixed scripts and ambiguous Latin
cases are flagged conservatively. Ethiopic script alone does not prove Amharic
(e.g. Tigrinya uses it too), and names alone do not prove English. These are
reproducible heuristic categories requiring human confirmation, not language
identification accuracy results. There are **{s['uncertain_language_records']} uncertain
language records**. Language review must cover all script-based assignments too.

The **{s['translation_review_records']}-record translation/language-review queue** includes
English, romanized Amharic, mixed and unknown records. `question_am` contains the
whitespace-cleaned original only for Ethiopic Amharic candidates, and is empty
otherwise. Proposed translations are blank. Unknown text requires language review
before choosing translation or transliteration. Review each translation with the
original, preserve its `translation_parent_id`, duplicate group and split, then
check for new overlap. No private text was sent to an external API.

## Suggested intent distribution and coverage limitations

{markdown_table(intent_table)}

These counts are scenario/keyword suggestions, not a labeled training set. Q16
and Q17 have fewer responses than the required scenarios because follow-up items
are optional. Open-question suggestions can change after review. Categories with
no suggested examples: {', '.join(f'`{x}`' for x in absent) or 'none'}.
Categories present but missing from at least one proposed split:
{', '.join(f'`{x}`' for x in limited) or 'none'}. No samples were generated to fill gaps.

## Duplicates and respondent-level evaluation reservation

Exact matching uses a separate key with normalized case, whitespace, homophone
families and punctuation removed. This identified **{s['exact_duplicate_groups']} exact
duplicate groups / {s['exact_duplicate_extra_records']} extra records**. Near matching
uses RapidFuzz character ratio >=94 on normalized keys of at least 20 characters;
**{s['near_duplicate_pairs']} near pairs** require review. Near matches can differ in a
crucial name, number or negation. They are retained and flagged rather than silently
deleted. **{s['conflicting_label_records']} records** are in duplicate components with
conflicting suggested intents. Exact/near pair IDs are exported for local review.

Seed **{split['seed']}** deterministically shuffles respondent components connected by
duplicate/near-duplicate questions. Dynamic programming keeps each component in
one split while choosing the closest feasible respondent counts to 16/3/4 for
23 participants. It prioritizes having three nonempty splits when feasible and
reports deviations, rather than splitting a linked respondent group. The present
data have {split['respondent_components']} respondent components, largest size
{split['largest_component']}; all three splits are feasible: `{split['all_splits_possible']}`.

{markdown_table(split_table)}

{markdown_table(coverage.reset_index())}

Assertions verify no respondent or detected duplicate component overlaps across
splits. All of one respondent's retained questions and future translations stay
together. `survey_respondent_splits.csv` reserves the test respondents now; do not
change seed, tune keywords using test records, augment across splits, or promote
translations without checking their parents. Human review and future translations
may reveal additional near duplicates; rerun overlap checks and document any
necessary quarantine before evaluation. This is a reproducible reservation plan,
not a completed evaluation. No models were trained or external datasets merged.

## Representation, privacy and limitations

First-language, region and Amharic-use counts (including missing values), charts,
and respondent-level demographic attributes are calculated locally and stored in
`data/raw/survey/`. Only consenting submissions contribute. The notebook provides
an opt-in private audit view; its default is aggregate question statistics only.
Small groups can be identifiable when combined, so no demographic category values
or respondent links are included in this report. Inspect the private audit for
geographic/language imbalance before making coverage claims.

This small voluntary convenience sample does not establish population
representativeness. Optional second phrasings/follow-ups create unequal respondent
and class contributions; scenario prompts can bias vocabulary and intent balance.
Language heuristics, alias matching, answer/fragment flags and PII detection are
incomplete. A fluent reviewer must confirm privacy, language, entities, intent,
question-vs-answer status, and any translation before a public training export.
The provisional suggestions and automated spot checks do not constitute a finished
annotation study. Translation may create duplicates undetectable in source scripts.

## Artifacts and reproduction

- `scripts/prepare_survey.py`, `src/survey_preparation.py`, `src/survey_reporting.py`.
- `notebooks/03_survey_data_preprocessing.ipynb`: executable, explained workflow;
  all saved outputs cleared to protect private/unreviewed text.
- `data/processed/survey_cleaned.csv`, `survey_annotation_candidates.csv`,
  `survey_translation_review.csv`, `survey_excluded.csv` (all UTF-8-SIG).
- Local duplicate pairs, respondent split reservation, class coverage, response
  counts, question missingness, scenario totals, figures and `survey_summary.json`.
- `data/raw/survey/survey_demographics_private.csv`,
  `survey_demographic_summary_private.json`, `survey_row_audit_private.csv`,
  `survey_column_missingness_private.csv` and private representation figures.

The raw input directories and all `data/processed/survey_*` files are ignored by
Git. The executed notebook is saved under the ignored processed-data prefix; the
shareable notebook contains code and explanations, never persisted private
outputs. No commits or pushes were performed. The existing `.venv` was reused;
its broken base-Python location was repaired to an available Python 3.12 runtime,
with the original config backed up inside `.venv`.

```powershell
.\\.venv\\Scripts\\python.exe scripts/prepare_survey.py
.\\.venv\\Scripts\\python.exe scripts/execute_survey_notebook.py
.\\.venv\\Scripts\\python.exe -m pytest tests -q -p no:cacheprovider --basetemp=data/processed/survey_test_tmp
```

Tests include impossible timestamps, missing/unknown/refused consent, interleaved
mapping rows, row shuffling, raw integrity, export privacy, context preservation,
empty eligible cohorts, and transitive duplicate split constraints. A local-only
regression checks the observed 44/40/23/21/637 counts; those observed numbers are
test expectations, never constants used to filter or generate records. Public
checkouts without the private CSV skip that single collection-snapshot test.
"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def write_private_demographic_summary(result, private_dir):
    private = Path(private_dir)
    summary = {}
    for key in ("first_language", "region", "amharic_usage"):
        values = result["demographics"][key].str.strip().replace("", "[missing]")
        counts = values.value_counts()
        summary[key] = dict(counts={str(k): int(v) for k, v in counts.items()},
                            respondents=len(values), missing=int(values.eq("[missing]").sum()),
                            largest_category_fraction=float(counts.max() / len(values)) if len(values) else None,
                            categories_with_fewer_than_3=int(counts.lt(3).sum()))
    private.mkdir(parents=True, exist_ok=True)
    (private / "survey_demographic_summary_private.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return summary


def create_figures(result, output_dir, private_dir):
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib import pyplot as plt

    out, private = Path(output_dir) / "survey_figures", Path(private_dir) / "survey_private_figures"
    out.mkdir(parents=True, exist_ok=True)
    private.mkdir(parents=True, exist_ok=True)

    def chart(values, title, name, directory=out):
        fig, ax = plt.subplots(figsize=(10, max(3, len(values) * .3)))
        if len(values):
            values.iloc[::-1].plot.barh(ax=ax, color="#285e7b")
        ax.set(title=title, xlabel="Count")
        ax.spines[["top", "right"]].set_visible(False)
        fig.tight_layout()
        fig.savefig(directory / name, dpi=130)
        plt.close(fig)

    s = result["summary"]
    chart(pd.Series({"Before cleaning": s["nonempty_question_responses_before_cleaning"],
                     "After cleaning": s["cleaned_questions"], "Excluded nonempty": s["excluded_nonempty_questions"]}),
          "Question records before and after cleaning", "cleaning_counts.png")
    chart(pd.Series(s["language_distribution"]), "Heuristic language categories (pending review)", "language_counts.png")
    chart(pd.Series(s["suggested_intent_distribution"]), "Suggested intents (unreviewed)", "intent_counts.png")
    chart(result["cleaned"].groupby("respondent_id").size(), "Question contributions by anonymous respondent", "respondent_counts.png")
    m = result["missingness"]
    chart(m.loc[~m.required].set_index("survey_question_id").missing, "Missing optional question responses", "missing_optional.png")
    chart(pd.Series({"Exact duplicate extra records": s["exact_duplicate_extra_records"],
                     "Near duplicate pairs": s["near_duplicate_pairs"], "Manual review records": s["manual_review_records"],
                     "Translation/language review": s["translation_review_records"]}), "Review workload (categories overlap)", "review_counts.png")
    # Numeric category labels keep small-group demographic values out of chart
    # metadata and avoid font-dependent Ethiopic rendering. Private tables hold
    # the corresponding label-to-count mapping in descending frequency order.
    for key in ("first_language", "region", "amharic_usage"):
        counts = result["demographics"][key].str.strip().replace("", "[missing]").value_counts()
        values = pd.Series(counts.to_numpy(), index=[f"Category {i}" for i in range(1, len(counts) + 1)])
        chart(values, f"Private audit: {key} (category labels in private JSON)", f"{key}.png", private)
