from pathlib import Path


def test_learn_screen_uses_recommendation_and_unit_selector():
    source = Path("app/gui/unit_view.py").read_text(encoding="utf-8")

    assert "Continue Learning" in source
    assert "Select Unit" in source
    assert "CTkComboBox" in source
    assert "Playable Units" not in source
    assert "index // 2" not in source


def test_translation_tiles_are_not_embedded_in_learn_unit_lessons():
    unit_source = Path("app/gui/unit_view.py").read_text(encoding="utf-8")
    app_source = Path("app/gui/app.py").read_text(encoding="utf-8")

    assert "Translation Tiles" not in unit_source
    assert "show_translation_tiles" not in unit_source
    assert '("translation", "Translation", self.show_translation)' in app_source


def test_translation_view_uses_cefr_categories_and_mode_toggle():
    source = Path("app/gui/translation_tile_view.py").read_text(encoding="utf-8")

    assert 'LEVEL_OPTIONS = ("A1", "A2", "B1", "B2")' in source
    assert 'TILE_MODE = "Tiles"' in source
    assert 'TYPING_MODE = "Typing"' in source
    assert "CTkSegmentedButton" in source
    assert "attach_accent_selector" in source
