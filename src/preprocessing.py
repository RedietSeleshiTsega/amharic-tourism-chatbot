"""Conservative matching views; never apply these functions to offset-bearing text."""

import re
import unicodedata


AMHARIC_CHARACTER_GROUPS = (
    ("ሀሁሂሃሄህሆ", "ሐሑሒሓሔሕሖ", "ኀኁኂኃኄኅኆ"),
    ("ሰሱሲሳሴስሶ", "ሠሡሢሣሤሥሦ"),
    ("አኡኢኣኤእኦ", "ዐዑዒዓዔዕዖ"),
    ("ጸጹጺጻጼጽጾ", "ፀፁፂፃፄፅፆ"),
)
AMHARIC_CHARACTER_MAP = str.maketrans({
    variant: canonical
    for group in AMHARIC_CHARACTER_GROUPS
    for family in group[1:]
    for canonical, variant in zip(group[0], family)
})
PUNCTUATION_MAP = str.maketrans({
    "፡": " ", "።": ".", "፣": ",", "፤": ";",
    "፥": ":", "፦": ":", "፧": "?", "፨": ".",
})


def clean_whitespace(text):
    """Use NFC and collapse Unicode whitespace without removing words or numbers."""
    if not isinstance(text, str):
        raise TypeError("Expected text as a string")
    return " ".join(unicodedata.normalize("NFC", text).split())


def normalize_amharic_characters(text):
    """Fold four common homophone families, preserving vowel order.

    This is a lossy retrieval convention, not a spelling correction. In particular,
    ሐ/ኀ→ሀ, ሠ→ሰ, ዐ→አ and ፀ→ጸ may merge distinct names or historical forms.
    Do not fold ሃ→ሀ, transliterate, stem, or remove negation/question words.
    """
    return unicodedata.normalize("NFC", text).translate(AMHARIC_CHARACTER_MAP)


def normalize_text(text, *, fold_amharic=True):
    """Return a separate, idempotent view for questions, keywords and aliases.

    Map Ethiopic punctuation to ASCII equivalents (word separator to space),
    case-fold Latin text, and standardize punctuation spacing. Digits, Ethiopic
    numerals, decimal points, hyphens, apostrophes and all words are preserved.
    Disable homophone folding where orthographic distinctions matter.
    """
    text = clean_whitespace(text)
    if fold_amharic:
        text = normalize_amharic_characters(text)
    text = text.translate(PUNCTUATION_MAP).casefold()
    text = re.sub(r"\s+([.,;:?!])", r"\1", text)
    text = re.sub(r"([,;:?!])(?=[^\W\d_])", r"\1 ", text)
    return clean_whitespace(text)
