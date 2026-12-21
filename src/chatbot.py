"""Reusable offline chatbot. ML intent prediction is never replaced by keywords."""

from pathlib import Path
import json

from src.dialogue_manager import DialogueManager
from src.entity_extraction import EntityExtractor
from src.intent_classifier import IntentClassifier
from src.preprocessing import normalize_text
from src.retrieval import KnowledgeBase, message_result
from src.survey_preparation import language_category


ROOT = Path(__file__).resolve().parents[1]
COMMANDS = {
    "greeting": {"hello", "hi", "ሰላም", "ጤና ይስጥልኝ", "selam", "tenayistilign"},
    "gratitude": {"thanks", "thank you", "አመሰግናለሁ", "እናመሰግናለን", "ameseginalehu"},
    "reset": {"/reset", "reset", "clear", "አጽዳ"},
}


def model_status(root=ROOT, classifier=None):
    root = Path(root)
    path, metadata_path = root / "models/intent_classifier.joblib", root / "models/model_metadata.json"
    try:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8")) if metadata_path.exists() else {}
    except (ValueError, OSError):
        metadata = {}
    available = bool(classifier is not None and getattr(classifier, "pipeline", None) is not None)
    return dict(available=available, artifact_exists=path.exists(), declared_status=metadata.get("status", "missing_metadata"),
        training_mode=metadata.get("training_mode", "reviewed"),
        evaluation_provisional=metadata.get("evaluation_provisional", False),
        supported_intents=list(metadata.get("supported_intents", [])) if available else [],
        reason=None if available else "No validated fitted classifier is available; automatic tourism intent prediction is unavailable.")


class TourismChatbot:
    def __init__(self, root=ROOT, *, classifier=None, extractor=None, knowledge_base=None):
        self.root = Path(root)
        self.extractor = extractor or EntityExtractor()
        self.kb = knowledge_base or KnowledgeBase(extractor=self.extractor)
        self.model_load_error = None
        if classifier is None:
            try:
                classifier = IntentClassifier(self.root / "models/intent_classifier.joblib", self.root / "models/model_metadata.json")
            except Exception as exc:
                self.model_load_error = type(exc).__name__
                classifier = IntentClassifier()
        self.classifier = classifier
        self.dialogue = DialogueManager()

    def reset(self):
        self.dialogue.reset()

    def status(self):
        return model_status(self.root, self.classifier) | dict(knowledge_base=self.kb.coverage(), model_load_error=self.model_load_error)

    def _finish(self, result, question, extraction, prediction, mechanism, language):
        result = result.copy()
        result.update(original_question=question, normalized_question=extraction["normalized_question"],
            language=language, extracted_entities=extraction, prediction=prediction, intent_mechanism=mechanism)
        if result.get("retrieval_method") != "conversation_reset":
            self.dialogue.remember_answer(result)
        result["dialogue_state"] = self.dialogue.snapshot()
        return result

    def _retrieve_plan(self, plan):
        if "answer_am" in plan:
            return plan
        result = self.kb.retrieve(plan["intent"], plan.get("entity_id"), origin_id=plan.get("origin_id"))
        if result["retrieval_method"] == "origin_required":
            self.dialogue.state.pending_clarification = dict(kind="origin", intent=plan["intent"], choices=[])
        elif result["retrieval_method"] == "entity_required":
            self.dialogue.state.pending_clarification = dict(kind="destination", intent=plan["intent"], choices=result["choices"])
        return result

    def respond(self, question):
        if not isinstance(question, str):
            raise TypeError("question must be text")
        extraction = self.extractor.extract(question)
        language, _ = language_category(question)
        if not question.strip():
            return self._finish(message_result("empty_input", "እባክዎ ጥያቄ ያስገቡ።", "Please enter a question."), question, extraction, None, "input_validation", language)
        command = normalize_text(question).strip(".!? ")
        for intent, forms in COMMANDS.items():
            if command in {normalize_text(f) for f in forms}:
                if intent == "reset":
                    self.reset()
                    result = message_result("conversation_reset", "ውይይቱ ተጽድቷል።", "Conversation cleared.", status="dialogue")
                else:
                    result = self.kb.retrieve(intent, "general")
                return self._finish(result, question, extraction, None, "explicit_conversational_command", language)
        resumed = self.dialogue.resume(question, extraction)
        if resumed:
            result = self._retrieve_plan(resumed)
            return self._finish(result, question, extraction, None, "pending_slot_reply", language)
        prediction = self.classifier.predict(question)
        intent = prediction.get("intent")
        if prediction.get("reason") == "out_of_scope":
            return self._finish(self.kb.retrieve("out_of_scope", "general"), question, extraction, prediction, "trained_ml_fallback", language)
        if prediction.get("uncertain", True) or not intent:
            missing = prediction.get("reason") == "model_not_trained"
            result = message_result("model_unavailable" if missing else "uncertain_intent",
                "የሰለጠነ የጥያቄ መለያ ሞዴል አልተጫነም። ከተመራ ፍለጋ ቦታና ርዕስ ይምረጡ።" if missing else "ጥያቄዎን በሌላ መንገድ ይግለጹ።",
                "No trained intent model is available. Choose a place and topic in guided lookup." if missing else "Please rephrase or choose the place and topic in guided lookup.", status="fallback")
            return self._finish(result, question, extraction, prediction, "ml_unavailable" if missing else "ml_uncertain", language)
        allowed = {r["intent"] for r in self.kb.records}
        if intent not in allowed:
            result = message_result("unsupported_intent", "ለዚህ ጥያቄ መረጃ የለኝም።", "I have no information for that intent.", status="fallback", intent=intent)
        else:
            plan = self.dialogue.resolve(intent, question, extraction)
            result = self._retrieve_plan(plan)
        return self._finish(result, question, extraction, prediction, "trained_ml", language)

    def lookup(self, intent, entity_id=None, origin_id=None):
        """Explicit user-selected KB lookup, visibly distinct from ML prediction."""
        if intent not in {r["intent"] for r in self.kb.records}:
            raise ValueError("Choose an existing knowledge-base intent")
        if entity_id is not None and entity_id not in self.extractor.aliases and entity_id != "general":
            raise ValueError("Choose an existing entity")
        if origin_id is not None and origin_id not in self.extractor.aliases:
            raise ValueError("Choose an existing origin")
        extraction = self.extractor.extract("", fuzzy=False)
        plan = self.dialogue.resolve(intent, "", extraction, entity_id=entity_id, origin_id=origin_id)
        result = self._retrieve_plan(plan)
        return self._finish(result, "", extraction, None, "explicit_user_selection_not_ml", "unknown")
