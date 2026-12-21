"""Explicit test fixtures, never real human labels or participant records."""
import json
from pathlib import Path

import pandas as pd
import pytest

import src.human_evaluation as module
from src.survey_preparation import digest_file

ROOT=Path(__file__).resolve().parents[1]


@pytest.fixture
def project(tmp_path):
    (tmp_path/"data/processed").mkdir(parents=True)
    (tmp_path/"models").mkdir()
    (tmp_path/"data/intents.json").write_bytes((ROOT/"data/intents.json").read_bytes())
    rows=[dict(question_id=f"fixture_{i}",original_question=f"fixture question {i}",dialogue_context="fixture context",
        intent="historical_information",planned_split="test",model_question=f"fixture question {i}",
        human_confirmed_intent="",human_reviewer="",human_notes="") for i in range(2)]
    pd.DataFrame(rows).to_csv(tmp_path/"data/processed"/module.SOURCE,index=False,encoding="utf-8-sig")
    model=tmp_path/"models/intent_classifier.joblib"
    model.write_bytes(b"unit-test-only fixture; not an actual trained artifact")
    metadata=dict(status="trained",model_sha256=digest_file(model),test_sample_count=2,
        test_metrics={"accuracy":.5},metric_convention="fixture reference metrics, not project results")
    (tmp_path/"models/model_metadata.json").write_text(json.dumps(metadata),encoding="utf-8")
    return tmp_path


def test_init_is_blind_pending_and_does_not_overwrite_work(project):
    f,path=module.prepare_review(project)
    assert list(f.columns)==module.REVIEW_COLUMNS
    assert not any("predict" in c or "score" in c for c in f)
    assert f.review_status.eq("pending").all() and f.human_verified_intent.eq("").all()
    f.loc[0,"reviewer_notes"]="fixture draft note"
    f.to_csv(path,index=False,encoding="utf-8-sig")
    again,_=module.prepare_review(project)
    assert again.loc[0,"reviewer_notes"]=="fixture draft note"


def test_incomplete_review_does_not_evaluate_scenario_suggestions_as_human(project,monkeypatch):
    monkeypatch.setattr(module.joblib,"load",lambda *_:pytest.fail("No human-verified rows should be predicted"))
    result=module.evaluate_human_reviews(project)
    assert result["human_metrics"] is None and result["review_counts"]["pending"]==2
    assert result["scenario_provisional_metrics"]["accuracy"]==.5
    assert result["retrained"] is False and result["tuned_on_test"] is False


def test_editing_source_text_or_inserting_prediction_columns_is_rejected(project):
    f,path=module.prepare_review(project)
    f.loc[0,"original_question"]="changed fixture text"
    f.to_csv(path,index=False,encoding="utf-8-sig")
    with pytest.raises(ValueError,match="Do not edit source"):module.prepare_review(project)
    path.unlink()
    f,path=module.prepare_review(project)
    f["predicted_intent"]="fixture"
    f.to_csv(path,index=False,encoding="utf-8-sig")
    with pytest.raises(ValueError,match="predictions and extra fields"):module.prepare_review(project)


@pytest.mark.parametrize("column,value",[("question_id","foreign"),("review_status","auto_verified"),("human_verified_intent","not_in_taxonomy")])
def test_foreign_ids_invalid_statuses_and_unknown_labels_fail_closed(project,column,value):
    f,path=module.prepare_review(project)
    f.loc[0,column]=value;f.to_csv(path,index=False,encoding="utf-8-sig")
    with pytest.raises(ValueError):module.prepare_review(project)


def test_flags_require_reason_and_reviewer_and_do_not_enter_metrics(project):
    f,path=module.prepare_review(project)
    f.loc[0,"review_status"]="ambiguous";f.to_csv(path,index=False,encoding="utf-8-sig")
    with pytest.raises(ValueError,match="reviewer"):module.prepare_review(project)
    f.loc[0,["reviewer","reviewer_notes"]]=["fixture_not_a_person","fixture missing context"]
    f.loc[1,["review_status","reviewer","reviewer_notes"]]=["unusable","fixture_not_a_person","fixture unusable"]
    f.to_csv(path,index=False,encoding="utf-8-sig")
    r=module.evaluate_human_reviews(project)
    assert r["human_review_complete"] and r["human_evaluated_samples"]==0 and r["human_metrics"] is None


def test_partial_explicit_review_uses_corrected_label_and_never_fits_or_changes_model(project,monkeypatch):
    f,path=module.prepare_review(project)
    f.loc[0,["review_status","human_verified_intent","reviewer"]]=["verified","location_information","fixture_not_a_person"]
    f.to_csv(path,index=False,encoding="utf-8-sig")
    calls=[]
    class FrozenOnly:
        def fit(self,*_):pytest.fail("Human test evaluation must never fit")
        def predict(self,questions):
            calls.extend(questions)
            return ["historical_information"]*len(questions)
    monkeypatch.setattr(module.joblib,"load",lambda *_:FrozenOnly())
    before={p:p.read_bytes() for p in (project/"models").iterdir()}
    r=module.evaluate_human_reviews(project)
    assert r["human_metrics"]["accuracy"]==0
    assert r["human_evaluated_samples"]==1 and r["human_metrics_status"]=="partial_review_subset_not_final"
    assert calls==["fixture question 0"] and all(p.read_bytes()==b for p,b in before.items())


def test_draft_intent_does_not_count_without_explicit_verified_status(project):
    f,path=module.prepare_review(project)
    f.loc[0,"human_verified_intent"]="historical_information"
    f.to_csv(path,index=False,encoding="utf-8-sig")
    r=module.evaluate_human_reviews(project)
    assert r["human_evaluated_samples"]==0 and r["review_counts"]["pending"]==2
