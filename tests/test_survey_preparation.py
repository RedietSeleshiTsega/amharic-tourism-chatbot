"""Synthetic privacy/consent regressions plus optional local source verification."""

import hashlib
import json
from pathlib import Path

import pandas as pd
import pytest

from src.survey_preparation import (
    AGREEMENT_VALUES, LANGUAGES, SCENARIO_INTENTS, allocate_respondents,
    assert_no_survey_leakage, find_duplicates, language_category, parse_timestamps,
    prepare_survey, reshape_and_clean, separate_survey_rows, survey_schema,
)


ROOT = Path(__file__).resolve().parents[1]
CONSENT = "Consent / I agree to participate."
DEMO = ["Background / First language", "Background / Region you grew up in",
        "Background / How frequently do you use Amharic?"]


def survey_row(timestamp="12/10/2026 08:15:30", consent="I agree", text="Where is the museum?"):
    row = {"Timestamp": timestamp, CONSENT: consent, **{c: "private" for c in DEMO}}
    row.update({f"Open / Open Question {i}": text for i in range(1, 4)})
    row.update({f"Q{i:02d}_{p} — Prompt": text for i in range(1, 16) for p in "AB"})
    row.update({"Q16 — Follow-up": text, "Q17 — Follow-up": text})
    return row


def taxonomy():
    return {label: {"survey_question_id": scenario} for scenario, label in SCENARIO_INTENTS.items()} | {
        k: {"survey_question_id": None} for k in ("greeting", "gratitude", "out_of_scope", "location_information")}


def test_rows_are_classified_by_timestamp_and_explicit_consent_even_when_interleaved():
    raw = pd.DataFrame([
        survey_row("Q01", "historical_information", "metadata must not become a question"),
        survey_row(),
        survey_row("12/11/2026 09:00:00", "I do not agree", "private refused text"),
        survey_row("12/12/2026 09:00:00", "", "private missing consent"),
        survey_row("not a timestamp", "I agree", "invalid timestamp"),
        survey_row("Open Questions", "Manual annotation"),
        survey_row("12/13/2026 09:00:00", "እስማማለሁ / I agree"),
        survey_row("Manual", "gratitude"),
    ]).sample(frac=1, random_state=17)
    audit, _ = separate_survey_rows(raw, survey_schema(raw), taxonomy())
    assert audit.eligible.sum() == 2
    assert audit.row_type.value_counts().to_dict() == {
        "intent_mapping_metadata": 3, "consenting_submission": 2,
        "nonconsenting_submission": 1, "quarantined_unknown_consent": 1,
        "quarantined_invalid_timestamp": 1}
    assert audit.loc[raw.Timestamp.eq("not a timestamp"), "eligible"].eq(False).all()


@pytest.mark.parametrize("consent", ["true", "yes", "1", "agreed", "I disagree", "I agree later",
                                         "I do not agree", "አልስማማም / I do not agree", ""])
def test_unknown_or_refused_consent_cannot_admit_a_response(consent):
    raw = pd.DataFrame([survey_row(consent=consent)])
    audit, _ = separate_survey_rows(raw, survey_schema(raw), taxonomy())
    assert not audit.eligible.any()


def test_consent_normalization_is_exact_and_whitespace_tolerant():
    raw = pd.DataFrame([survey_row(consent="  I   AGREE  ")])
    audit, _ = separate_survey_rows(raw, survey_schema(raw), taxonomy())
    assert audit.eligible.all()


def test_timestamp_parser_rejects_impossible_dates_partial_dates_and_metadata():
    values = pd.Series(["12/10/2026 8:01:02", "2026-12-10T08:01:02", "2026-12-10 08:01:02",
                        "02/30/2026 08:01:02", "13/10/2026 08:01:02", "Q01", "Manual", "", "2026", "1796889600", "12/10/2026"])
    assert parse_timestamps(values).notna().tolist() == [True] * 3 + [False] * 8


def test_mapping_text_is_not_mistaken_for_nonconsenting_participants():
    raw = pd.DataFrame([survey_row("Q01", "historical_information"),
                        survey_row("Q01", "transportation"), survey_row("Manual", "made_up_intent")])
    audit, _ = separate_survey_rows(raw, survey_schema(raw), taxonomy())
    assert audit.row_type.tolist() == ["intent_mapping_metadata", "quarantined_invalid_timestamp", "quarantined_invalid_timestamp"]
    assert not audit.eligible.any()


def test_missing_or_unrecognized_columns_fail_closed():
    raw = pd.DataFrame([survey_row()])
    with pytest.raises(ValueError):
        survey_schema(raw.drop(columns=[CONSENT]))
    with pytest.raises(ValueError):
        survey_schema(raw.assign(Email="should never be exported"))


@pytest.mark.parametrize("text, expected", [
    ("ላሊበላ የት ይገኛል?", "amharic_ethiopic"),
    ("Where is the museum?", "english"), ("harer heje mn ley", "romanized_amharic"),
    ("አዲስ hotel የት ነው?", "code_mixed"), ("2 bed room alew", "romanized_amharic"),
    ("ethiopia visa alat?", "romanized_amharic"), ("hotel alew where", "code_mixed"),
    ("bonjour", "unknown"), ("123", "unknown"), ("你好", "unknown")])
def test_conservative_language_categories(text, expected):
    assert language_category(text)[0] == expected


def test_cleaning_preserves_original_flags_pii_and_keeps_no_keyword_questions():
    row = survey_row(text="  Where?\n ")
    row["Q01_A — Prompt"] = "N/A"
    row["Q02_A — Prompt"] = "My email is person@example.com"
    row["Q03_A — Prompt"] = "Call +251 91 123 4567"
    row["Q04_A — Prompt"] = "   "
    row["Q16 — Follow-up"] = "ስንት ነው?"
    raw = pd.DataFrame([row])
    schema = survey_schema(raw)
    raw.index = ["R001"]
    result = reshape_and_clean(raw, schema, {}, {})
    assert len(result) == 34
    assert result.exclusion_reason.eq("meaningless_placeholder").sum() == 1
    assert result.exclusion_reason.eq("possible_personal_information").sum() == 2
    assert result.loc[result.survey_question_id.eq("OPEN01"), "original_question"].iloc[0] == "  Where?\n "
    assert result.intent.eq("").all()
    assert result.loc[result.language.ne("amharic_ethiopic"), "question_am"].eq("").all()
    assert result.loc[result.survey_question_id.isin(["Q16", "Q17"]), "dialogue_context"].ne("").all()
    assert result.loc[result.survey_question_id.eq("OPEN01"), "exclusion_reason"].eq("").all()


def test_transitive_duplicates_and_respondent_links_stay_in_one_split():
    frame = pd.DataFrame([
        dict(question_id="a", respondent_id="R001", normalized_question="Where is the historical museum?"),
        dict(question_id="b", respondent_id="R002", normalized_question="Where is the historical museum!"),
        dict(question_id="c", respondent_id="R002", normalized_question="Where is the historic museum?"),
        dict(question_id="d", respondent_id="R003", normalized_question="When are the museums open?"),
        dict(question_id="e", respondent_id="R004", normalized_question="How to travel to Lalibela?"),
    ])
    groups, pairs = find_duplicates(frame)
    frame["duplicate_group"] = frame.question_id.map(groups)
    assert not pairs.empty
    ids = frame.respondent_id.unique()
    plan, _ = allocate_respondents(frame, ids, seed=42)
    again, _ = allocate_respondents(frame.sample(frac=1, random_state=3), ids[::-1], seed=42)
    pd.testing.assert_frame_equal(plan, again)
    merged = frame.merge(plan, on="respondent_id")
    assert_no_survey_leakage(merged)
    assert merged.loc[merged.respondent_id.isin(["R001", "R002"]), "split"].nunique() == 1


def test_generic_geography_cannot_label_an_open_question_as_location():
    raw = pd.DataFrame([survey_row(text="Where can I find beautiful landscapes in Ethiopia?")], index=["R001"])
    keywords = {"categories": {"location_information": [{"concept": "generic_geography", "variants": ["Ethiopia"]}]}}
    result = reshape_and_clean(raw, survey_schema(raw), keywords, {})
    opened = result[result.scenario_id.eq("OPEN")]
    assert opened.suggested_intent.eq("").all()
    assert opened.review_reasons.str.contains("weak_keyword_evidence", regex=False).all()
    assert opened.exclusion_reason.eq("").all()


def write_synthetic_project(tmp_path, rows):
    (tmp_path / "data/raw/survey").mkdir(parents=True)
    for name, obj in (("intents", taxonomy()), ("destination_aliases", {})):
        (tmp_path / f"data/{name}.json").write_text(json.dumps(obj), encoding="utf-8")
    source = tmp_path / "data/raw/survey/survey_responses.csv"
    pd.DataFrame(rows).to_csv(source, index=False, encoding="utf-8-sig")
    return source


def test_export_privacy_partition_and_raw_integrity(tmp_path):
    source = write_synthetic_project(tmp_path, [survey_row(), survey_row("Q01", "historical_information"),
         survey_row("12/11/2026 09:01:02", "I do not agree", "refused_secret")])
    before = source.read_bytes()
    result = prepare_survey(tmp_path)
    assert source.read_bytes() == before
    assert result["summary"]["consenting_respondents"] == 1
    assert result["summary"]["nonempty_question_responses_before_cleaning"] == 35
    assert result["summary"]["nonconsenting_respondents"] == 1
    assert result["summary"]["metadata_rows"] == 1
    for name in ("survey_cleaned.csv", "survey_annotation_candidates.csv", "survey_translation_review.csv", "survey_excluded.csv"):
        path = tmp_path / "data/processed" / name
        assert path.read_bytes().startswith(b"\xef\xbb\xbf")
        text = path.read_text(encoding="utf-8-sig")
        assert "refused_secret" not in text and "private" not in text
        frame = pd.read_csv(path, encoding="utf-8-sig", keep_default_na=False)
        assert not set(["Timestamp", CONSENT, *DEMO, "first_language", "region"]) & set(frame)
    assert set(result["cleaned"].language) <= set(LANGUAGES)
    assert result["cleaned"].intent.eq("").all()
    assert len(result["demographics"]) == 1


def test_no_consent_produces_empty_exports_without_crashing(tmp_path):
    write_synthetic_project(tmp_path, [survey_row(consent="I do not agree"), survey_row("Q01", "historical_information")])
    result = prepare_survey(tmp_path)
    assert result["cleaned"].empty
    assert result["summary"]["consenting_respondents"] == 0


def test_real_csv_structural_counts_and_order_independence():
    source = ROOT / "data/raw/survey/survey_responses.csv"
    if not source.exists():
        source = ROOT / "data/survey/survey_responses.csv"
    if not source.exists():
        pytest.skip("Private survey source is intentionally unavailable in public checkouts")
    before = hashlib.sha256(source.read_bytes()).hexdigest()
    raw = pd.read_csv(source, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    schema = survey_schema(raw)
    intents = json.loads((ROOT / "data/intents.json").read_text(encoding="utf-8"))
    # Observed collection assertions belong in tests, never in selection logic.
    assert raw.shape == (44, 40)
    for frame in (raw, raw.sample(frac=1, random_state=7), raw.iloc[::-1].reset_index(drop=True)):
        audit, _ = separate_survey_rows(frame, schema, intents)
        assert audit.valid_timestamp.sum() == 23
        assert audit.eligible.sum() == 23
        assert audit.row_type.eq("intent_mapping_metadata").sum() == 21
        assert audit.row_type.eq("nonconsenting_submission").sum() == 0
        cols = [q["column"] for q in schema["questions"]]
        assert frame.loc[audit.eligible, cols].apply(lambda s: s.str.strip().ne("")).sum().sum() == 637
    assert hashlib.sha256(source.read_bytes()).hexdigest() == before
