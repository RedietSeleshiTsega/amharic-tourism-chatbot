"""Classification metrics for the survey-only classifier and human evaluator."""
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score

def metric_values(truth, predictions, labels):
    if not len(truth):
        raise ValueError("No evaluation examples")
    return dict(
        accuracy=float(accuracy_score(truth, predictions)),
        macro_precision=float(precision_score(truth, predictions, labels=labels, average="macro", zero_division=0)),
        macro_recall=float(recall_score(truth, predictions, labels=labels, average="macro", zero_division=0)),
        macro_f1=float(f1_score(truth, predictions, labels=labels, average="macro", zero_division=0)),
        weighted_f1=float(f1_score(truth, predictions, labels=labels, average="weighted", zero_division=0)))
