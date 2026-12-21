"""Dialogue-slot tests do not pretend a trained intent model exists."""

from src.dialogue_manager import DialogueManager
from src.entity_extraction import EntityExtractor


def test_destination_memory_origin_prompt_and_fragment_reply():
    d, e = DialogueManager(), EntityExtractor()
    d.resolve("historical_information", "Lalibela", e.extract("Lalibela"))
    r = d.resolve("transportation", "How can I get there?", e.extract("How can I get there?"))
    assert r["retrieval_method"] == "origin_required" and d.state.current_destination == "lalibela"
    resumed = d.resume("ከአዲስ አበባ", e.extract("ከአዲስ አበባ"))
    assert resumed == dict(intent="transportation", entity_id="lalibela", origin_id="addis_ababa")
    assert d.state.pending_clarification is None


def test_destination_change_and_unknown_location_do_not_use_stale_subject():
    d, e = DialogueManager(), EntityExtractor()
    d.resolve("location_information", "Harar", e.extract("Harar"))
    d.resolve("location_information", "Hawassa", e.extract("Hawassa"))
    assert d.state.current_destination == "hawassa"
    r = d.resolve("location_information", "Where is Atlantis?", e.extract("Where is Atlantis?"))
    assert r["retrieval_method"] == "entity_required"


def test_multiple_entities_and_fuzzy_matches_require_explicit_confirmation():
    d, e = DialogueManager(), EntityExtractor()
    r = d.resolve("historical_information", "Harar and Lalibela", e.extract("Harar and Lalibela"))
    assert r["retrieval_method"] == "multiple_entities" and d.state.current_destination is None
    d.reset()
    r = d.resolve("historical_information", "Lalibella", e.extract("Lalibella"))
    assert r["retrieval_method"] == "confirm_entity" and d.state.current_destination is None
    confirmed = d.resume("yes", e.extract("yes"))
    assert confirmed["entity_id"] == "lalibela"


def test_origin_only_is_remembered_while_destination_is_missing():
    d, e = DialogueManager(), EntityExtractor()
    d.resolve("transportation", "from Addis Ababa", e.extract("from Addis Ababa"))
    assert d.state.origin_location == "addis_ababa"
    assert d.state.pending_clarification["kind"] == "destination"


def test_separate_managers_and_reset_are_isolated():
    a, b, e = DialogueManager(), DialogueManager(), EntityExtractor()
    a.resolve("historical_information", "Lalibela", e.extract("Lalibela"))
    assert b.state.current_destination is None
    a.reset()
    assert all(value is None for value in a.snapshot().values())
