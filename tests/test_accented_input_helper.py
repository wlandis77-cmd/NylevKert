import pytest

pytest.importorskip("customtkinter")

from app.gui.accented_input_helper import HUNGARIAN_ACCENT_CHARS, LOWER_HUNGARIAN_ACCENT_CHARS, insert_accent_character


class FakeInput:
    def __init__(self, text: str = "", cursor: int = 0) -> None:
        self.text = text
        self.cursor = cursor
        self.focused = False

    def insert(self, index, value: str) -> None:
        if index == "insert":
            position = self.cursor
        elif index == "end":
            position = len(self.text)
        else:
            position = int(index)
        self.text = f"{self.text[:position]}{value}{self.text[position:]}"
        self.cursor = position + len(value)

    def focus_set(self) -> None:
        self.focused = True


def test_insert_accented_character_preserves_cursor_location():
    widget = FakeInput("szia", cursor=2)

    insert_accent_character(widget, "á")

    assert widget.text == "száia"
    assert widget.cursor == 3
    assert widget.focused is True


def test_insert_accented_character_appends_when_insert_cursor_fails():
    class AppendOnlyInput(FakeInput):
        def insert(self, index, value: str) -> None:
            if index == "insert":
                raise RuntimeError("no insert cursor")
            super().insert(index, value)

    widget = AppendOnlyInput("jo", cursor=1)

    insert_accent_character(widget, "ó")

    assert widget.text == "joó"
    assert widget.focused is True


def test_accent_helper_exposes_lowercase_buttons_without_duplicate_uppercase_buttons():
    assert LOWER_HUNGARIAN_ACCENT_CHARS == ["á", "é", "í", "ó", "ö", "ő", "ú", "ü", "ű"]
    assert HUNGARIAN_ACCENT_CHARS == [
        "á",
        "é",
        "í",
        "ó",
        "ö",
        "ő",
        "ú",
        "ü",
        "ű",
        "Á",
        "É",
        "Í",
        "Ó",
        "Ö",
        "Ő",
        "Ú",
        "Ü",
        "Ű",
    ]
    assert len(LOWER_HUNGARIAN_ACCENT_CHARS) == 9
