"""Real missing-model behavior, and conditional integration with an explicit test double."""

from pathlib import Path

from src.chatbot import TourismChatbot
from src.intent_classifier import IntentClassifier


class ScriptedClassifier:
    """Controlled integration fixture, never an actual ML model or benchmark."""
    pipeline = None

    def __init__(self, intents):
        self.intents = iter(intents)
        self.calls = 0

    def predict(self, question):
        self.calls += 1
        intent = next(self.intents)
        return dict(intent=intent, uncertain=False, score=None, score_type="test_double", reason="test_double")


def test_missing_model_is_explicit_and_never_replaced_by_keywords():
    bot = TourismChatbot(classifier=IntentClassifier())
    assert not bot.status()["available"] and bot.status()["supported_intents"] == []
    r = bot.respond("Where is Harar?")
    assert r["retrieval_method"] == "model_unavailable" and not r["entry_id"]
    assert r["prediction"]["intent"] is None and r["original_question"] == "Where is Harar?"


def test_greetings_thanks_empty_input_and_reset_work_without_model():
    bot = TourismChatbot()
    assert bot.respond("ሰላም")["entry_id"] == "KB065"
    assert bot.respond("ameseginalehu")["entry_id"] == "KB066"
    assert bot.respond(" ")["retrieval_method"] == "empty_input"
    bot.lookup("location_information", "harar")
    assert bot.respond("/reset")["retrieval_method"] == "conversation_reset"
    assert all(v is None for v in bot.dialogue.snapshot().values())


def test_guided_lookup_and_origin_reply_use_actual_stored_answers():
    bot = TourismChatbot()
    r = bot.lookup("historical_information", "lalibela")
    assert r["entry_id"] == "KB001" and r["intent_mechanism"] == "explicit_user_selection_not_ml"
    r = bot.lookup("transportation", "lalibela")
    assert r["retrieval_method"] == "origin_required"
    r = bot.respond("ከአዲስ አበባ")
    assert r["entry_id"] == "KB002" and r["intent_mechanism"] == "pending_slot_reply"
    assert r["prediction"] is None


def test_conditional_model_integration_and_multilingual_entity_flow():
    model = ScriptedClassifier(["location_information", "transportation", "location_information"])
    bot = TourismChatbot(classifier=model)
    assert bot.respond("Harar yet new?")["entry_id"] == "KB019"
    r = bot.respond("How can I get there?")
    assert r["retrieval_method"] == "origin_required" and model.calls == 2
    r = bot.respond("from Addis Ababa")
    assert r["retrieval_method"] == "no_matching_record" and model.calls == 2
    assert bot.respond("ሐዋሳ የት ነው?")["entry_id"] == "KB025"


def test_model_uncertainty_does_not_trigger_a_factual_answer():
    class Uncertain:
        def predict(self, question):
            return dict(intent=None, suggested_intent="location_information", uncertain=True,
                        score=.1, score_type="svm_top_two_margin", reason="below_validation_threshold")
    r = TourismChatbot(classifier=Uncertain()).respond("Harar")
    assert r["status"] == "fallback" and r["intent_mechanism"] == "ml_uncertain" and not r["entry_id"]


def test_another_option_costs_and_accommodation_memory_do_not_invent_prices():
    bot = TourismChatbot()
    r = bot.lookup("accommodation", "hawassa")
    assert r["entry_id"] == "KB008" and bot.dialogue.state.mentioned_accommodation["entry_id"] == "KB008"
    assert bot.lookup("alternative_recommendation")["entry_id"] == "KB017"
    assert bot.lookup("travel_budget", "hawassa")["entry_id"] == "KB016"
    assert bot.lookup("entrance_fee", "lalibela")["record_type"] == "fallback"


def test_new_sessions_and_reset_do_not_share_destinations():
    a, b = TourismChatbot(), TourismChatbot()
    a.lookup("location_information", "harar")
    assert b.dialogue.state.current_destination is None
    a.reset()
    assert a.dialogue.state.current_destination is None
