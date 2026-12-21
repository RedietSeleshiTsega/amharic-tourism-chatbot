"""Retrieve stored text/provenance, never invented or cross-destination facts."""

import pytest

from src.retrieval import KnowledgeBase


@pytest.fixture(scope="module")
def kb():
    return KnowledgeBase()


def test_exact_record_preserves_answers_and_source(kb):
    r = kb.retrieve("location_information", "harar")
    original = kb.by_id["KB019"]
    assert r["entry_id"] == "KB019" and r["answer_am"] == original["answer_am"]
    assert r["answer_en"] == original["answer_en"] and r["source_url"] == original["source_url"]
    assert r["verification_status"] == original["verification_status"] and r["is_factual"]


def test_missing_lalibela_location_is_not_invented(kb):
    r = kb.retrieve("location_information", "lalibela")
    assert r["status"] == "fallback" and not r["entry_id"] and not r["is_factual"]


def test_general_clarification_is_not_presented_as_fact(kb):
    r = kb.retrieve("travel_budget", "lalibela")
    assert r["entry_id"] == "KB016" and r["record_type"] == "clarification"
    assert not r["is_factual"] and not r["source_url"]


@pytest.mark.parametrize("intent, entity, entry", [("entrance_fee", "lalibela", "KB050"), ("opening_hours", "harar", "KB061")])
def test_missing_prices_and_hours_use_stored_fallbacks(kb, intent, entity, entry):
    r = kb.retrieve(intent, entity)
    assert r["entry_id"] == entry and r["record_type"] == "fallback" and not r["is_factual"]


def test_route_matches_known_origin_and_requires_departure(kb):
    assert kb.retrieve("transportation", "lalibela")["retrieval_method"] == "origin_required"
    assert kb.retrieve("transportation", "lalibela", origin_id="addis_ababa")["entry_id"] == "KB002"
    wrong = kb.retrieve("transportation", "lalibela", origin_id="harar")
    assert wrong["status"] == "fallback" and wrong["retrieval_method"] == "route_not_available"


def test_general_visa_and_food_do_not_answer_foreign_scope(kb):
    assert kb.retrieve("visa_information")["entry_id"] == "KB011"
    assert kb.retrieve("traditional_food")["entry_id"] == "KB012"
    assert kb.retrieve("visa_information", "unknown_country")["retrieval_method"] == "unknown_entity"


def test_alternatives_do_not_switch_to_an_unrequested_city(kb):
    r = kb.alternatives("accommodation", "hawassa", "KB008")
    assert not r["entry_id"] and r["status"] == "fallback"
    assert kb.retrieve("alternative_recommendation", "hawassa")["entry_id"] == "KB017"


def test_kb_intent_coverage_distinguishes_facts(kb):
    c = kb.coverage()
    assert c["records"] == 67 and len(c["intents"]) == 21
    assert c["record_types"]["fact"] == 43 and "entrance_fee" not in c["factual_intents"]


def test_duplicate_entry_ids_fail_closed(kb):
    with pytest.raises(ValueError):
        KnowledgeBase(records=[kb.records[0], kb.records[0]])
