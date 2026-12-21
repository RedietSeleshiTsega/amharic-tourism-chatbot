"""Deterministic retrieval from the existing KB; no generated tourism facts."""

from collections import Counter
from pathlib import Path
import json
from urllib.parse import urlparse

from src.entity_extraction import EntityExtractor


ROOT = Path(__file__).resolve().parents[1]


def message_result(reason, am, en, *, status="clarification", intent=None, entity_id=None, choices=None):
    return dict(status=status, answer_am=am, answer_en=en, entry_id=None, source_url=None, source_name=None,
        record_type=status, verification_status="project-authored interaction guidance; not a tourism fact",
        date_accessed=None, requires_update=False, retrieval_method=reason, intent=intent,
        entity_id=entity_id, choices=choices or [], is_factual=False)


class KnowledgeBase:
    def __init__(self, path=None, records=None, extractor=None):
        self.extractor = extractor or EntityExtractor()
        self.records = records if records is not None else json.loads(Path(path or ROOT / "data/knowledge_base.json").read_text(encoding="utf-8"))
        if not isinstance(self.records, list):
            raise ValueError("Knowledge base must be a list")
        ids = [r.get("entry_id") for r in self.records]
        if not all(ids) or len(set(ids)) != len(ids):
            raise ValueError("Knowledge base entry IDs must be present and unique")
        for r in self.records:
            if not all(r.get(k) for k in ("entity_id", "intent", "record_type", "answer_am", "verification_status")):
                raise ValueError(f"Incomplete knowledge base record: {r.get('entry_id')}")
        self.by_id = {r["entry_id"]: r for r in self.records}

    def coverage(self):
        return dict(records=len(self.records), intents=dict(Counter(r["intent"] for r in self.records)),
                    factual_intents=dict(Counter(r["intent"] for r in self.records if r["record_type"] == "fact")),
                    record_types=dict(Counter(r["record_type"] for r in self.records)),
                    entities=len({r["entity_id"] for r in self.records}))

    @staticmethod
    def format_record(record, method):
        url = record.get("source_url", "")
        valid_url = bool(url and urlparse(url).scheme in {"http", "https"} and urlparse(url).netloc)
        kind = record["record_type"]
        return dict(status="answer" if kind in {"fact", "conditional_guidance"} else "dialogue" if kind == "dialogue" else kind,
            answer_am=record["answer_am"], answer_en=record.get("answer_en") or None,
            entry_id=record["entry_id"], entity_id=record["entity_id"], intent=record["intent"],
            source_url=url if valid_url else None, source_name=record.get("source_name") or None,
            record_type=kind, verification_status=record["verification_status"], date_accessed=record.get("date_accessed") or None,
            requires_update=record.get("requires_update", False), license=record.get("license"),
            retrieval_method=method, choices=[], is_factual=kind in {"fact", "conditional_guidance"})

    def retrieve(self, intent, entity_id=None, *, origin_id=None, exclude_ids=()):
        if entity_id is not None and entity_id not in self.extractor.aliases and entity_id != "general":
            return message_result("unknown_entity", "የሚደገፍ ቦታ ይምረጡ።", "Choose a supported place or topic.", intent=intent)
        candidates = [r for r in self.records if r["intent"] == intent and r["entry_id"] not in exclude_ids]
        exact = [r for r in candidates if entity_id and r["entity_id"] == entity_id]
        if intent == "transportation" and exact:
            # A route in a canonical question does not establish arbitrary routes.
            applicable = []
            for r in exact:
                route = self.extractor.extract(r.get("canonical_question_am", ""), fuzzy=False)["route"]
                if origin_id is None and route["origin_id"]:
                    return message_result("origin_required", "ከየት ይነሳሉ?", "Where will you depart from?", intent=intent, entity_id=entity_id)
                if origin_id and route["origin_id"] != origin_id:
                    continue
                applicable.append(r)
            exact = applicable
            if not exact:
                return message_result("route_not_available", "ለዚህ መነሻና መድረሻ የተረጋገጠ መረጃ የለኝም።",
                    "I have no verified information for that origin and destination.", status="fallback", intent=intent, entity_id=entity_id)
        if len(exact) == 1:
            return self.format_record(exact[0], "exact_entity_intent")
        if len(exact) > 1:
            return message_result("multiple_records", "የትኛውን መረጃ ይፈልጋሉ?", "Which information do you need?",
                intent=intent, entity_id=entity_id, choices=[r["entry_id"] for r in exact])
        general = [r for r in candidates if r["entity_id"] == "general"]
        if len(general) == 1:
            return self.format_record(general[0], "general_intent_guidance")
        # National visa and food records are appropriate only for a general query.
        default = {"visa_information": "ethiopia", "traditional_food": "food"}.get(intent)
        scoped = [r for r in candidates if default and r["entity_id"] == default]
        if not entity_id and len(scoped) == 1:
            return self.format_record(scoped[0], "national_intent_information")
        if not entity_id and candidates:
            return message_result("entity_required", "የትኛውን ቦታ ማለትዎ ነው?", "Which place or topic do you mean?", intent=intent,
                choices=sorted({r["entity_id"] for r in candidates}))
        return message_result("no_matching_record", "ለዚህ ጥያቄና ቦታ የተረጋገጠ መረጃ የለኝም።",
            "I have no verified information for that question and place.", status="fallback", intent=intent, entity_id=entity_id)

    def alternatives(self, intent, entity_id, previous_entry_id):
        """Only another record for the same requested scope can be an alternative."""
        return self.retrieve(intent, entity_id, exclude_ids=[previous_entry_id] if previous_entry_id else [])
