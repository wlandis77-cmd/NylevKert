from pathlib import Path


def test_textbook_view_is_locked_to_bundled_epub():
    source = Path("app/gui/textbook_view.py").read_text(encoding="utf-8")

    assert "hungarian_textbook.epub" in source
    assert "filedialog" not in source
    assert "askopenfilename" not in source
    assert "Choose EPUB" not in source
    assert "textbook_epub_path" not in source
    assert "Downloads" not in source
