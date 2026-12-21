"""Blind CSV review and evaluation of the unchanged, training-fitted classifier."""

from datetime import datetime, timezone
import json
from pathlib import Path

import joblib
import pandas as pd
from sklearn.metrics import classification_report, confusion_matrix

from src.intent_training import metric_values
from src.survey_preparation import digest_file

SOURCE = "intent_scenario_test_annotations_for_verification.csv"
REVIEW = "intent_final_test_review.csv"
REVIEW_COLUMNS = ["question_id", "original_question", "dialogue_context", "scenario_derived_intent",
                  "human_verified_intent", "review_status", "reviewer_notes", "reviewer", "reviewed_at_utc"]
STATUSES = {"pending", "verified", "ambiguous", "unusable"}


def read_csv(path):
    return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")


def reference_frame(root):
    frame = read_csv(Path(root) / "data/processed" / SOURCE)
    if not frame.question_id.is_unique or frame.empty or frame.planned_split.ne("test").any():
        raise ValueError("Expected the unique, reserved held-out test cohort")
    return frame


def validate_reviews(review, reference, intents):
    if set(review.columns) != set(REVIEW_COLUMNS):
        raise ValueError("Use only the blind review columns; predictions and extra fields are not permitted")
    if not review.question_id.is_unique or set(review.question_id) != set(reference.question_id):
        raise ValueError("Review IDs must equal the complete frozen test cohort")
    expected = reference.set_index("question_id")
    for r in review.itertuples():
        source = expected.loc[r.question_id]
        if (r.original_question != source.original_question or r.dialogue_context != source.dialogue_context
                or r.scenario_derived_intent != source.intent):
            raise ValueError(f"Do not edit source question/context/scenario: {r.question_id}")
        if r.review_status not in STATUSES:
            raise ValueError(f"Invalid review status: {r.question_id}")
        if r.human_verified_intent and r.human_verified_intent not in intents:
            raise ValueError(f"Intent outside the taxonomy: {r.question_id}")
        if r.review_status != "pending" and not r.reviewer.strip():
            raise ValueError(f"A completed review needs a reviewer: {r.question_id}")
        if r.review_status == "verified" and not r.human_verified_intent:
            raise ValueError(f"Verified rows need an explicit human intent: {r.question_id}")
        if r.review_status in {"ambiguous", "unusable"}:
            if r.human_verified_intent or not r.reviewer_notes.strip():
                raise ValueError(f"Flagged rows need notes and an empty human intent: {r.question_id}")
    return review


def prepare_review(root, path=None):
    root = Path(root)
    path = Path(path) if path else root / "data/processed" / REVIEW
    reference = reference_frame(root)
    intents = json.loads((root / "data/intents.json").read_text(encoding="utf-8"))
    if path.exists():
        return validate_reviews(read_csv(path), reference, intents), path
    # Existing legacy human fields must never be ignored or silently promoted.
    for name in ("human_confirmed_intent", "human_reviewer", "human_notes"):
        if name in reference and reference[name].str.strip().ne("").any():
            raise ValueError("Legacy human entries exist; reconcile them into the blind schema without overwriting them")
    frame = reference[["question_id", "original_question", "dialogue_context"]].copy()
    frame["scenario_derived_intent"] = reference.intent
    for column in REVIEW_COLUMNS[4:]:
        frame[column] = "pending" if column == "review_status" else ""
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(path, index=False, encoding="utf-8-sig")
    return frame, path


def review_interactively(root, reviewer, path=None, input_fn=input, output_fn=print):
    if not reviewer.strip():
        raise ValueError("Provide your reviewer name/initials explicitly")
    frame, path = prepare_review(root, path)
    intents = json.loads((Path(root) / "data/intents.json").read_text(encoding="utf-8"))
    for i in frame.index[frame.review_status.eq("pending")]:
        row = frame.loc[i]
        output_fn(f"\n{row.question_id}\nQuestion: {row.original_question}\nOriginal context: {row.dialogue_context or '(none)'}\nScenario proposal: {row.scenario_derived_intent}")
        output_fn("Intents: " + ", ".join(intents))
        action = input_fn("Type accept, an intent ID, ambiguous, unusable, skip or quit: ").strip()
        if action == "quit":
            break
        if action == "skip":
            continue
        if action not in {"accept", "ambiguous", "unusable"} and action not in intents:
            output_fn("Unrecognized action; left pending.")
            continue
        status = action if action in {"ambiguous", "unusable"} else "verified"
        notes = input_fn("Reviewer notes (required for ambiguous/unusable): ").strip()
        if status != "verified" and not notes:
            output_fn("Flag needs a reason; left pending.")
            continue
        frame.loc[i, ["human_verified_intent", "review_status", "reviewer_notes", "reviewer", "reviewed_at_utc"]] = [
            row.scenario_derived_intent if action == "accept" else action if status == "verified" else "",
            status, notes, reviewer, datetime.now(timezone.utc).isoformat()]
        # Persist after every explicit human action; never infer a review status.
        frame.to_csv(path, index=False, encoding="utf-8-sig")
    return frame


def evaluate_human_reviews(root, review_path=None, output_dir=None):
    root = Path(root)
    frame, path = prepare_review(root, review_path)
    reference = reference_frame(root)
    intents = list(json.loads((root / "data/intents.json").read_text(encoding="utf-8")))
    metadata_path, model_path = root / "models/model_metadata.json", root / "models/intent_classifier.joblib"
    before = {str(p): digest_file(p) for p in (model_path, metadata_path)}
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    if metadata.get("status") != "trained" or metadata.get("model_sha256") != before[str(model_path)]:
        raise ValueError("Frozen fitted model/hash mismatch")
    counts = {s: int(frame.review_status.eq(s).sum()) for s in sorted(STATUSES)}
    verified = frame.loc[frame.review_status.eq("verified")].copy()
    complete = counts["pending"] == 0
    result = dict(reference_records=len(frame), status="complete_human_review" if complete else "incomplete_human_review",
        review_counts=counts, human_review_complete=complete, human_review_fraction=(len(frame)-counts["pending"])/len(frame),
        human_evaluated_samples=len(verified), human_metrics=None, human_evaluation=None,
        human_metrics_status="not_available" if verified.empty else "completed_review_usable_subset" if complete else "partial_review_subset_not_final",
        scenario_provisional_metrics=metadata["test_metrics"], scenario_provisional_samples=metadata["test_sample_count"],
        scenario_metric_convention=metadata["metric_convention"],
        human_metric_convention="all 21 fixed taxonomy labels; zero_division=0; only verified rows; exclusions/pending reported separately",
        prediction_basis="raw frozen pipeline.predict before runtime abstention; original question only, not annotation context",
        model_sha256=before[str(model_path)], metadata_sha256=before[str(metadata_path)], review_sha256=digest_file(path),
        review_interface_has_predictions=False, retrained=False, tuned_on_test=False)
    predictions = pd.DataFrame(columns=["question_id", "human_verified_intent", "predicted_intent", "correct"])
    if not verified.empty:
        model = joblib.load(model_path)
        original = reference.set_index("question_id").loc[verified.question_id, "model_question"].tolist()
        predicted = model.predict(original)
        truth = verified.human_verified_intent.tolist()
        result["human_metrics"] = metric_values(truth, predicted, intents)
        result["human_evaluation"] = dict(labels=intents, classification_report=classification_report(truth, predicted, labels=intents, output_dict=True, zero_division=0),
            confusion_matrix=confusion_matrix(truth, predicted, labels=intents).tolist())
        predictions = pd.DataFrame(dict(question_id=verified.question_id.tolist(), human_verified_intent=truth,
            predicted_intent=predicted, correct=[a==b for a,b in zip(truth,predicted)]))
    if any(digest_file(p) != h for p, h in before.items()):
        raise RuntimeError("Frozen model/metadata changed during evaluation")
    out = Path(output_dir) if output_dir else root / "data/processed"
    out.mkdir(parents=True, exist_ok=True)
    (out / "intent_final_human_evaluation.json").write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    predictions.to_csv(out / "intent_final_human_predictions.csv", index=False, encoding="utf-8-sig")
    return result
