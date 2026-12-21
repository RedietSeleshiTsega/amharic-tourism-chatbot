"""Small multilingual TF-IDF classifiers with explicit uncertainty handling.

No stopword removal, stemming, translation or number deletion is performed.
The fitted Pipeline includes the project's normalization function so inference
and training apply exactly the same transformations.
"""

from dataclasses import dataclass
import inspect
import json
from pathlib import Path

import joblib
import numpy as np
from sklearn.dummy import DummyClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.preprocessing import FunctionTransformer
from sklearn.svm import LinearSVC

from src.preprocessing import normalize_text
from src.survey_preparation import digest_file


RANDOM_SEED = 42
FEATURES = ("word", "character", "combined")
# Only for the inference evidence gate: these remain in TF-IDF/model features.
# A generic instruction/question word alone cannot establish topical evidence.
GENERIC_QUERY_WORDS = set("""a an and are as at be by can could describe do does explain for from give
how i in is it me more my of on or please provide should some tell that the there
these this to us was were what when where which who why will with would you your
min mn mindin mindnew mindn new nw yet endet lemndn lemnden le please
ምን ምንድን ነው ናቸው የት መቼ እንዴት ለምን እና ወይም ስለ ንገረኝ አስረዳኝ""".split())


def content_word_evidence(features, questions):
    """Boolean evidence, not a domain/intention rule or a probability."""
    if not isinstance(features, FeatureUnion):
        return np.ones(len(questions), dtype=bool)
    word = dict(features.transformer_list).get("word")
    if word is None:
        return np.ones(len(questions), dtype=bool)
    matrix = word.transform(normalize_questions(questions))
    content = {i for i, token in enumerate(word.get_feature_names_out())
               if " " not in token and token not in GENERIC_QUERY_WORDS and not token.isdecimal()}
    return np.asarray([any(i in content for i in matrix.getrow(row).indices) for row in range(matrix.shape[0])])


@dataclass(frozen=True)
class ModelSpec:
    algorithm: str
    features: str
    class_weight: str | None = None

    @property
    def name(self):
        return f"{self.algorithm}:{self.features}:{self.class_weight or 'unweighted'}"


def experiment_specs():
    """16 lightweight configurations per sufficiently reviewed source regime."""
    return [ModelSpec("dummy", "word")] + [
        ModelSpec(algorithm, features, weight)
        for features in FEATURES
        for algorithm, weight in (("naive_bayes", None), ("logistic_regression", None),
                                  ("logistic_regression", "balanced"), ("linear_svm", None), ("linear_svm", "balanced"))]


def normalize_questions(questions):
    return [normalize_text(question) for question in questions]


def build_pipeline(spec, seed=RANDOM_SEED):
    if spec.features not in FEATURES:
        raise ValueError(f"Unknown feature configuration: {spec.features}")
    word = TfidfVectorizer(analyzer="word", token_pattern=r"(?u)\b\w+\b", ngram_range=(1, 2),
        lowercase=False, strip_accents=None, stop_words=None, min_df=1, sublinear_tf=True, max_features=30000)
    char = TfidfVectorizer(analyzer="char", ngram_range=(2, 5), lowercase=False,
        strip_accents=None, min_df=1, sublinear_tf=True, max_features=60000)
    features = {"word": word, "character": char, "combined": FeatureUnion([("word", word), ("character", char)])}[spec.features]
    if spec.algorithm == "dummy":
        classifier = DummyClassifier(strategy="most_frequent", random_state=seed)
    elif spec.algorithm == "naive_bayes":
        classifier = MultinomialNB(alpha=1.0)
    elif spec.algorithm == "logistic_regression":
        params = dict(max_iter=2000, class_weight=spec.class_weight, random_state=seed)
        # scikit-learn 1.10 introduces alpha and deprecates C. Use the installed
        # API explicitly, and record the fitted estimator's actual parameters.
        params["alpha" if "alpha" in inspect.signature(LogisticRegression).parameters else "C"] = 1.0
        classifier = LogisticRegression(**params)
    elif spec.algorithm == "linear_svm":
        classifier = LinearSVC(C=1.0, class_weight=spec.class_weight, random_state=seed, dual="auto", max_iter=5000)
    else:
        raise ValueError(f"Unknown algorithm: {spec.algorithm}")
    return Pipeline([("normalize", FunctionTransformer(normalize_questions, validate=False)),
                     ("features", features), ("classifier", classifier)])


def prediction_scores(pipeline, questions):
    """Return scores and their meaning; never softmax an SVM margin."""
    classifier = pipeline.named_steps["classifier"]
    if isinstance(classifier, DummyClassifier):
        return np.full(len(questions), np.nan), "unavailable_for_dummy"
    if hasattr(classifier, "predict_proba"):
        return np.asarray(pipeline.predict_proba(questions)).max(axis=1), "uncalibrated_predict_proba"
    values = np.asarray(pipeline.decision_function(questions))
    if values.ndim == 1:
        return 2 * np.abs(values), "svm_top_two_margin"
    ordered = np.sort(values, axis=1)
    return ordered[:, -1] - ordered[:, -2], "svm_top_two_margin"


def tune_uncertainty_policy(scores, truth, predictions, score_type, min_samples=20, min_each=5, target_precision=.8):
    """A small validation-only selective-accuracy search, not OOD calibration.

    Both correct and incorrect validation predictions are needed to investigate
    separation. Insufficient evidence leaves the chatbot in clarification mode.
    """
    policy = dict(enabled=False, threshold=None, score_type=score_type, target_accepted_accuracy=target_precision,
                  validation_samples=len(truth), reason="insufficient_validation_evidence",
                  fallback_without_validated_threshold=True)
    scores = np.asarray(scores, dtype=float)
    correct = np.asarray(truth) == np.asarray(predictions)
    if (len(truth) < min_samples or correct.sum() < min_each or (~correct).sum() < min_each
            or not np.isfinite(scores).all() or len(np.unique(scores)) < 2):
        return policy
    possibilities = []
    for threshold in np.unique(np.quantile(scores, np.linspace(0, 1, 21))):
        accepted = scores >= threshold
        if accepted.sum() >= min_each:
            precision = float(correct[accepted].mean())
            if precision >= target_precision:
                possibilities.append((float(accepted.mean()), precision, float(threshold), int(accepted.sum())))
    if not possibilities:
        policy["reason"] = "no_threshold_met_validation_target"
        return policy
    coverage, precision, threshold, count = max(possibilities, key=lambda p: (p[0], p[1], -p[2]))
    return policy | dict(enabled=True, threshold=threshold, validation_coverage=coverage,
        validation_accepted_accuracy=precision, validation_accepted_samples=count,
        reason="validation_only_threshold_not_ood_guarantee")


class IntentClassifier:
    """Load a local fitted model; return clarification when confidence is unresolved."""

    def __init__(self, model_path=None, metadata_path=None, *, pipeline=None, metadata=None):
        self.pipeline, self.metadata = pipeline, metadata or {}
        if model_path is not None and Path(model_path).exists() and metadata_path is not None and Path(metadata_path).exists():
            loaded = json.loads(Path(metadata_path).read_text(encoding="utf-8"))
            if loaded.get("status") == "trained" and loaded.get("model_sha256") == digest_file(model_path):
                self.pipeline, self.metadata = joblib.load(model_path), loaded
        if self.pipeline is not None and not hasattr(self.pipeline.named_steps["classifier"], "classes_"):
            raise ValueError("IntentClassifier requires a fitted pipeline")

    def predict(self, question):
        if not isinstance(question, str):
            raise TypeError("question must be text")
        candidate, score, score_type = None, None, None
        reason = "model_not_trained"
        if not question.strip():
            reason = "empty_question"
        elif self.pipeline is not None:
            vector = self.pipeline[:-1].transform([question])
            features = self.pipeline.named_steps["features"]
            if vector.nnz == 0:
                reason = "no_feature_overlap"
            elif not content_word_evidence(features, [question])[0]:
                # Character overlap alone is common for unrelated Latin words.
                # This is a conservative vocabulary-evidence gate, not a second
                # intent classifier, probability or a claim of OOD detection.
                reason = "insufficient_lexical_evidence"
            else:
                candidate = str(self.pipeline.predict([question])[0])
                scores, score_type = prediction_scores(self.pipeline, [question])
                score = float(scores[0]) if np.isfinite(scores[0]) else None
                policy = self.metadata.get("confidence_policy", {})
                if candidate == "out_of_scope":
                    reason = "out_of_scope"
                elif not policy.get("enabled") or policy.get("score_type") != score_type:
                    reason = "confidence_not_validated"
                elif score is None or score < policy["threshold"]:
                    reason = "below_validation_threshold"
                else:
                    return dict(intent=candidate, suggested_intent=candidate, uncertain=False, score=score,
                                score_type=score_type, reason="accepted_by_validation_policy", message=None)
        return dict(intent=None, suggested_intent=candidate, uncertain=True, score=score, score_type=score_type,
                    reason=reason, message="ጥያቄዎን በሌላ መንገድ ይግለጹ። / Please rephrase your question.")
