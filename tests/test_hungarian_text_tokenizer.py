from app.core.hungarian_text_tokenizer import tokenize_hungarian_text


def test_tokenizes_hungarian_text_with_accents():
    tokens = tokenize_hungarian_text("Árvíztűrő tükörfúrógép.")
    words = [token.text for token in tokens if token.is_word]

    assert words == ["Árvíztűrő", "tükörfúrógép"]


def test_punctuation_is_not_clickable():
    tokens = tokenize_hungarian_text("Szia, ház!")
    punctuation = [token.text for token in tokens if not token.is_word]

    assert ", " in punctuation
    assert "!" in punctuation


def test_line_breaks_are_preserved():
    tokens = tokenize_hungarian_text("házban\nkönyvben")

    assert any(token.text == "\n" and not token.is_word for token in tokens)


def test_common_inflected_words_are_clickable_tokens():
    tokens = tokenize_hungarian_text("A házban van a könyvön a jegyet jelölő címke.")
    words = [token.text for token in tokens if token.is_word]

    assert "házban" in words
    assert "könyvön" in words
    assert "jegyet" in words
