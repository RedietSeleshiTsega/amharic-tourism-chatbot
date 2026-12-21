"""Per-session dialogue slots. No intent classifier or keyword-label replacement."""

from dataclasses import asdict, dataclass, field
import re

from src.entity_extraction import PLACES
from src.preprocessing import normalize_text
from src.retrieval import message_result


@dataclass
class DialogueState:
    current_destination: str | None = None
    current_entity: str | None = None
    previous_intent: str | None = None
    origin_location: str | None = None
    mentioned_accommodation: dict | None = None
    pending_clarification: dict | None = None
    previous_retrieved_answer: dict | None = None


class DialogueManager:
    def __init__(self, state=None):
        self.state = state or DialogueState()

    def reset(self):
        self.state = DialogueState()

    def snapshot(self):
        return asdict(self.state)

    def resume(self, question, extraction):
        """Accept only a bounded entity/yes reply to a previously asked slot."""
        pending = self.state.pending_clarification
        if not pending:
            return None
        text = normalize_text(question).strip(".!? ")
        choices = pending.get("choices", [])
        ids = extraction["entity_ids"]
        if text in {"yes", "አዎ", "awo"} and len(choices) == 1:
            entity = choices[0]
        elif len(ids) == 1 and len(text.split()) <= 5 and not re.search(r"\?|ምን|እንዴት|\b(where|how|what|when|why)\b", text):
            entity = ids[0]
            if choices and entity not in choices:
                return None
        else:
            return None
        kind = pending["kind"]
        if kind == "origin":
            if entity not in PLACES:
                return None
            self.state.origin_location = entity
        else:
            self.state.current_entity = entity
            if entity in PLACES:
                self.state.current_destination = entity
        self.state.pending_clarification = None
        self.state.previous_intent = pending["intent"]
        return dict(intent=pending["intent"], entity_id=self.state.current_entity, origin_id=self.state.origin_location)

    @staticmethod
    def is_followup(text):
        return bool(re.search(r"\b(there|it|that|another)\b|how (?:much|can i get)|what about|እንዴት መሄድ|እዚ|ወደዚ|ቦታው|ስንት ነው|ሌላ|ዋጋው", text))

    def resolve(self, intent, question, extraction, *, entity_id=None, origin_id=None):
        text = normalize_text(question)
        state = self.state
        if entity_id is None and extraction["requires_confirmation"]:
            choices = list(dict.fromkeys([m["entity_id"] for m in extraction["mentions"] if m["requires_confirmation"]]
                                         + [m["entity_id"] for m in extraction["candidates"]]))
            state.pending_clarification = dict(kind="entity", intent=intent, choices=choices)
            return message_result("confirm_entity", "የትኛውን ቦታ ማለትዎ ነው? እባክዎ ያረጋግጡ።",
                "Please confirm the place or topic you mean.", intent=intent, choices=choices)
        ids = extraction["entity_ids"]
        if intent == "transportation":
            route = extraction["route"]
            if entity_id is None and (route["ambiguous"] or route["same_origin_destination"]):
                state.pending_clarification = dict(kind="destination", intent=intent, choices=[i for i in ids if i in PLACES])
                return message_result("route_roles_ambiguous", "መነሻና መድረሻዎን ይግለጹ።", "Please specify the origin and destination.", intent=intent, choices=ids)
            entity_id = entity_id or route["destination_id"]
            origin_id = origin_id or route["origin_id"] or state.origin_location
            if origin_id:
                state.origin_location = origin_id
        elif entity_id is None and len(ids) > 1:
            state.pending_clarification = dict(kind="entity", intent=intent, choices=ids)
            return message_result("multiple_entities", "የትኛውን ቦታ እንድመልስ ይፈልጋሉ?", "Which place should I answer about?", intent=intent, choices=ids)
        elif entity_id is None and len(ids) == 1:
            entity_id = ids[0]
        # Only a recognizable follow-up can reuse an omitted subject; a new
        # unknown named place must not silently inherit the previous destination.
        if not entity_id and self.is_followup(text):
            unknown_latin_name = re.search(r"\b(?:to|from|in|is)\s+[A-Z][a-z]{3,}\b", question)
            unknown_amharic_target = "ወደ " in text and not ids and "ወደዚ" not in text
            if not unknown_latin_name and not unknown_amharic_target:
                entity_id = state.current_destination if intent == "transportation" else state.current_entity
        if not entity_id:
            entity_id = {"visa_information": "ethiopia", "traditional_food": "food", "greeting": "general", "gratitude": "general", "out_of_scope": "general"}.get(intent)
        if not entity_id and intent not in {"destination_recommendation", "travel_budget", "alternative_recommendation"}:
            state.pending_clarification = dict(kind="destination", intent=intent, choices=[])
            return message_result("entity_required", "የትኛውን ቦታ ማለትዎ ነው?", "Which place or topic do you mean?", intent=intent)
        if entity_id and entity_id != "general":
            changed = state.current_entity != entity_id
            state.current_entity = entity_id
            if entity_id in PLACES:
                state.current_destination = entity_id
            if changed:
                state.mentioned_accommodation = None
        if origin_id:
            state.origin_location = origin_id
        state.previous_intent = intent
        if intent == "transportation" and not origin_id:
            state.pending_clarification = dict(kind="origin", intent=intent, choices=[])
            return message_result("origin_required", "ከየት ይነሳሉ?", "Where will you depart from?", intent=intent, entity_id=entity_id)
        state.pending_clarification = None
        return dict(intent=intent, entity_id=entity_id, origin_id=origin_id)

    def remember_answer(self, result):
        self.state.previous_retrieved_answer = result.copy()
        if result.get("intent") == "accommodation" and result.get("entry_id") and result.get("is_factual"):
            self.state.mentioned_accommodation = {k: result[k] for k in ("entry_id", "entity_id", "answer_am", "answer_en")}
