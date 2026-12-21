import unicodedata

import pytest

from src.preprocessing import clean_whitespace, normalize_text


def test_nfc_whitespace_and_case():
    assert normalize_text("  CAFE\u0301\t\n Addis  ") == unicodedata.normalize("NFC", "café addis")


def test_ethiopic_punctuation_preserves_question_words_negation_and_numbers():
    assert normalize_text("ምን፡ የት፧ አይደለም፣ አልሄድም። 2012 ፳፩ 3.5") == "ምን የት? አይደለም, አልሄድም. 2012 ፳፩ 3.5"


def test_homophones_preserve_vowel_order_and_can_be_disabled():
    assert normalize_text("ሐሑሒሓሔሕሖ ሠሡሢሣሤሥሦ ዐዑዒዓዔዕዖ ፀፁፂፃፄፅፆ") == "ሀሁሂሃሄህሆ ሰሱሲሳሴስሶ አኡኢኣኤእኦ ጸጹጺጻጼጽጾ"
    assert normalize_text("ሐረር", fold_amharic=False) == "ሐረር"
    assert normalize_text("ሃ ኣ ፩ 1") == "ሃ ኣ ፩ 1"


@pytest.mark.parametrize("text", ["ሐረር፡ የት ነው፧", "Don't remove 3.5 or ፫።", "ምን፣ለምን፤ አይደለም", "Fichee-Chambalaalla"])
def test_normalization_is_idempotent(text):
    assert normalize_text(normalize_text(text)) == normalize_text(text)


def test_matching_views_do_not_mutate_raw_answer_or_context():
    context = "  ሐረር፡ 2012  "
    answer = "ሐረር"
    start = context.index(answer)
    normalized = normalize_text(context)
    assert normalized != context
    assert context[start:start + len(answer)] == answer
    assert clean_whitespace(answer) == answer


def test_non_text_input_fails_explicitly():
    with pytest.raises(TypeError):
        normalize_text(None)
