from pathlib import Path


def test_home_dashboard_no_longer_renders_current_unit_activity_grid():
    source = Path("app/gui/dashboard.py").read_text(encoding="utf-8")

    assert "_lesson_preview" not in source
    assert "_unit_test_preview" not in source
    assert "Current Unit\", subtitle=\"Five lessons" not in source


def test_home_dashboard_leaves_sidebar_only_destinations_out_of_tile_grid():
    source = Path("app/gui/dashboard.py").read_text(encoding="utf-8")

    assert '"title": "Progress",' not in source
    assert '"title": "Import",' not in source
    assert '"title": "Settings",' not in source
    assert '"title": "Unit Data",' not in source


def test_home_dashboard_keeps_three_primary_learning_tiles():
    source = Path("app/gui/dashboard.py").read_text(encoding="utf-8")

    assert '"title": "Today\'s Focus",' not in source
    assert '"title": "Vocabulary Review",' in source
    assert '"title": "Verb Conjugation",' in source
    assert '"title": "Case Endings",' in source


def test_home_dashboard_tiles_are_not_fixed_to_clipping_height():
    source = Path("app/gui/dashboard.py").read_text(encoding="utf-8")

    assert "card.configure(height=170)" not in source
    assert "card.grid_propagate(False)" not in source


def test_home_dashboard_uses_full_height_static_frame():
    source = Path("app/gui/dashboard.py").read_text(encoding="utf-8")

    assert "content = ctk.CTkScrollableFrame" not in source
    assert "content = ctk.CTkFrame" in source
    assert 'sticky="nsew"' in source
    assert "content.grid_rowconfigure(2, weight=1)" in source
    assert "content.grid_rowconfigure(0, weight=" not in source
