from app.core.text_normalization import normalize_hungarian_text, similarity_score, word_diff


def test_normalization_preserves_hungarian_accents():
    assert normalize_hungarian_text("  Szia, ÉN tanuló vagyok!  ") == "szia én tanuló vagyok"


def test_normalization_collapses_spaces_and_strips_punctuation():
    assert normalize_hungarian_text("Szia...   en\tvagyok?") == "szia en vagyok"


def test_similarity_score_is_high_for_same_normalized_text():
    assert similarity_score("Szia, en tanulo vagyok.", "szia en tanulo vagyok") == 100


def test_word_diff_marks_missing_words():
    diff = word_diff("szia en tanulo vagyok", "szia en vagyok")

    assert {"type": "missing", "expected": "tanulo", "actual": ""} in diff
