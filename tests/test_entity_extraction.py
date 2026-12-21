"""Entity behavior against the project's actual alias dictionary."""

import pytest

from src.entity_extraction import EntityExtractor


@pytest.fixture(scope="module")
def extractor():
    return EntityExtractor()


@pytest.mark.parametrize("text, expected", [
    ("ላሊቤላ የት ነው?", "lalibela"), ("ሐረር", "harar"), ("ሀረር", "harar"),
    ("LALIBELA history", "lalibela"), ("harar yet new?", "harar"), ("Awasa", "hawassa"),
    ("Bale Mountains National Park", "bale_mountains"), ("Gonder", "gondar"),
    ("Fichee-Chambalaalla", "fichee"), ("አዲሳባ", "addis_ababa"),
])
def test_supported_names_and_spelling_variants(extractor, text, expected):
    assert expected in extractor.extract(text)["entity_ids"]


def test_longest_alias_and_word_boundaries(extractor):
    result = extractor.extract("Harar Jugol")
    assert len(result["mentions"]) == 1 and result["mentions"][0]["alias"] == "harar jugol"
    assert not extractor.extract("hararan lalibelan", fuzzy=False)["entity_ids"]


@pytest.mark.parametrize("text", ["from Addis Ababa to Lalibela", "ከአዲስ አበባ ወደ ላሊበላ", "Addis Ababa to Lalibela"])
def test_origin_destination_are_derived_from_markers(extractor, text):
    r = extractor.extract(text)["route"]
    assert r["origin_id"] == "addis_ababa" and r["destination_id"] == "lalibela"


def test_multiple_unmarked_places_are_ambiguous(extractor):
    r = extractor.extract("Harar and Lalibela")
    assert r["entity_ids"] == ["harar", "lalibela"] and r["route"]["ambiguous"]


def test_fuzzy_spelling_suggests_but_never_selects(extractor):
    r = extractor.extract("Lalibella")
    assert not r["entity_ids"] and r["requires_confirmation"]
    assert r["candidates"][0]["entity_id"] == "lalibela"
    assert r["candidates"][0]["method"] == "fuzzy_suggestion"
    assert not extractor.extract("Atlantis")["entity_ids"]


def test_exact_ambiguous_alias_requires_confirmation():
    e = EntityExtractor({"place_a": ["Shared"], "place_b": ["Shared"]}, ambiguous_aliases=[])
    r = e.extract("Shared")
    assert len(r["entity_ids"]) == 2 and r["requires_confirmation"]
