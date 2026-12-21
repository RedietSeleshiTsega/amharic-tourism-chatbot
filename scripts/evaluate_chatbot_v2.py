"""Compare the original and expanded KB with the same fitted chatbot.

Place in scripts/ and run: python scripts/evaluate_chatbot_v2.py
This is a diagnostic evaluation, not a human factual evaluation or model retraining.
"""
from pathlib import Path
from collections import defaultdict
import csv
import hashlib
import json
import sys
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def matches(actual, expected):
    if isinstance(expected, dict):
        return isinstance(actual, dict) and all(k in actual and matches(actual[k], v) for k, v in expected.items())
    return actual == expected


def rate(rows, field):
    values = [r[field] for r in rows if r[field] is not None]
    return {"passed": sum(bool(x) for x in values), "total": len(values),
            "percent": round(100 * sum(bool(x) for x in values) / len(values), 2) if values else None}


def evaluate(cases, bot, version):
    rows = []
    for case in cases:
        bot.reset()
        for turn, ref in enumerate(case["turns"], 1):
            result = bot.respond(ref["question"])
            prediction = result.get("prediction") or {}
            resolved_intent = prediction.get("intent") or result.get("intent")
            actual_entities = result["extracted_entities"]["entity_ids"]
            entry_ok = result["entry_id"] in ref["entries"]
            status_ok = result["status"] in ref["statuses"]
            context_ok = matches(result["dialogue_state"], ref["state"]) if "state" in ref else None
            intent_ok = ref["intent"] == resolved_intent
            entity_ok = set(ref["entities"]) == set(actual_entities)
            url = urlparse(result.get("source_url") or "")
            source_ok = bool(url.scheme in ("http", "https") and url.netloc and result.get("source_name")
                             and result.get("date_accessed")) if result.get("is_factual") else None
            rows.append({
                "version": version, "case_id": case["id"], "group": case["group"], "turn": turn,
                "language": ref["language"], "question": ref["question"],
                "expected_intent": ref["intent"], "actual_intent": resolved_intent,
                "suggested_intent": prediction.get("suggested_intent"),
                "prediction_reason": prediction.get("reason"), "intent_mechanism": result["intent_mechanism"],
                "expected_entities": ref["entities"], "actual_entities": actual_entities,
                "expected_entries": ref["entries"], "actual_entry": result["entry_id"],
                "expected_statuses": ref["statuses"], "actual_status": result["status"],
                "intent_match": intent_ok, "entity_match": entity_ok, "entry_status_match": entry_ok and status_ok,
                "context_match": context_ok, "factual_source_metadata_present": source_ok,
                "all_required": bool(intent_ok and entity_ok and entry_ok and status_ok and
                                     context_ok is not False and source_ok is not False),
                "retrieval_method": result.get("retrieval_method"), "answer_am": result.get("answer_am"),
                "answer_en": result.get("answer_en"), "source_url": result.get("source_url"),
            })
    return rows


def summarize(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[row["group"]].append(row)
    def stats(group):
        return {key: rate(group, key) for key in
                ("intent_match", "entity_match", "entry_status_match", "context_match",
                 "factual_source_metadata_present", "all_required")}
    return {"all": stats(rows), **{name: stats(group) for name, group in groups.items()}}


def main():
    from src.chatbot import TourismChatbot
    from src.intent_classifier import IntentClassifier
    from src.entity_extraction import EntityExtractor
    from src.retrieval import KnowledgeBase

    model = ROOT / "models/intent_classifier.joblib"
    meta = ROOT / "models/model_metadata.json"
    original = ROOT / "data/knowledge_base.json"
    upgraded = ROOT / "data/kb_v2/knowledge_base.json"
    old_cases = ROOT / "evaluation/chatbot_cases.json"
    smoke_cases = ROOT / "evaluation/submission_smoke_cases.json"
    extra_cases = ROOT / "data/kb_v2/new_retrieval_cases.json"

    inputs = [model, meta, original, upgraded, old_cases, smoke_cases, extra_cases,
              ROOT / "data/intents.json", ROOT / "data/destination_aliases.json", ROOT / "data/tourism_keywords.json"]
    frozen = ROOT / "evaluation/reference_manifest.json"
    if frozen.exists():
        inputs.append(frozen)
    before = {p.relative_to(ROOT).as_posix(): sha(p) for p in inputs}

    if frozen.exists():
        expected = read_json(frozen)["sha256"].get("evaluation/chatbot_cases.json")
        if expected and before["evaluation/chatbot_cases.json"] != expected:
            raise RuntimeError("Original frozen chatbot reference has changed; preserve its original file.")

    cases = []
    for source, group in ((old_cases, "original"), (smoke_cases, "supplemental")):
        cases.extend(dict(c, group=group) for c in read_json(source)["cases"])
    for case in read_json(extra_cases)["cases"]:
        cases.append({"id": case["id"], "group": "new_kb_questions",
                      "turns": [{"question": case["question"], "language": "amharic",
                                 "intent": case["intent"], "entities": [case["entity"]],
                                 "entries": [case["entry"]], "statuses": [case["status"]]}]})
    assert len({c["id"] for c in cases}) == len(cases), "Duplicate diagnostic case ID"

    # Load one fitted classifier and use it for both versions. Never fit or tune.
    classifier = IntentClassifier(model, meta)
    extractor = EntityExtractor()
    baseline_bot = TourismChatbot(ROOT, classifier=classifier, extractor=extractor,
                                  knowledge_base=KnowledgeBase(path=original, extractor=extractor))
    upgraded_bot = TourismChatbot(ROOT, classifier=classifier, extractor=extractor,
                                  knowledge_base=KnowledgeBase(path=upgraded, extractor=extractor))
    if not baseline_bot.status()["available"] or not upgraded_bot.status()["available"]:
        raise RuntimeError("The fitted model is unavailable; cannot evaluate automatic chat.")

    a = evaluate(cases, baseline_bot, "original")
    b = evaluate(cases, upgraded_bot, "expanded")
    assert [(r["case_id"], r["turn"]) for r in a] == [(r["case_id"], r["turn"]) for r in b]
    if any(sha(ROOT / p) != h for p, h in before.items()):
        raise RuntimeError("An input file changed during testing.")

    summary = {
        "scope": "Fixed diagnostic conversation checks; not independent population accuracy or human judgments of factual correctness/Amharic.",
        "cases": len(cases), "turns_per_version": len(a),
        "original": summarize(a), "expanded": summarize(b),
        "new_kb_questions_gained_correct_entry_and_status": sum(
            y["entry_status_match"] and not x["entry_status_match"] for x, y in zip(a, b)
            if x["group"] == "new_kb_questions"),
        "existing_turns_lost_correct_entry_and_status": sum(
            x["entry_status_match"] and not y["entry_status_match"] for x, y in zip(a, b)
            if x["group"] != "new_kb_questions"),
        "same_model": True, "model_retrained": False, "tuned_on_test": False,
        "human_answer_review_performed": False, "input_sha256": before,
    }

    out = ROOT / "data/processed"
    out.mkdir(parents=True, exist_ok=True)
    (out / "chatbot_v2_diagnostic_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    csv_path = out / "chatbot_v2_diagnostic_results.csv"
    with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
        all_rows = a + b
        writer = csv.DictWriter(f, fieldnames=list(all_rows[0]))
        writer.writeheader()
        writer.writerows({k: json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v
                          for k, v in r.items()} for r in all_rows)
    print(json.dumps({k: v for k, v in summary.items() if k != "input_sha256"}, indent=2, ensure_ascii=True))
    print("Saved:", out / "chatbot_v2_diagnostic_summary.json")
    print("Saved:", csv_path)


if __name__ == "__main__":
    main()
