from pathlib import Path

from app.core.curriculum_loader import CurriculumLoader
from app.gui.lesson_view import available_lesson_tabs


def test_lesson_tabs_are_generated_only_for_available_content():
    course = CurriculumLoader("curriculum").load("hungarian")
    lessons = course.units[0].lessons

    assert available_lesson_tabs(lessons[0]) == ["Grammar"]
    assert available_lesson_tabs(lessons[1]) == ["Vocab"]
    assert available_lesson_tabs(lessons[2]) == ["Read"]
    assert available_lesson_tabs(lessons[3]) == ["Listen"]
    assert available_lesson_tabs(lessons[4]) == ["Write"]
    assert available_lesson_tabs(lessons[5]) == ["Speak"]
    assert available_lesson_tabs(lessons[6]) == ["Quiz"]


def test_listening_view_exposes_audio_speed_choices():
    source = Path("app/gui/lesson_view.py").read_text(encoding="utf-8")

    assert "LISTENING_SPEED_OPTIONS" in source
    assert "0.50x" in source
    assert "0.75x" in source
    assert "1.00x" in source
    assert "CTkSegmentedButton" in source
    assert "speed=LISTENING_SPEED_OPTIONS.get" in source
