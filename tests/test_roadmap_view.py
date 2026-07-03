from app.core.curriculum_loader import CurriculumLoader
from app.core.spine import CourseSpineLoader
from app.gui import theme
from app.gui.unit_data_view import level_accent, playable_unit_lookup


def test_unit_data_playable_unit_lookup_uses_playable_curriculum_numbers():
    course = CurriculumLoader("curriculum").load("hungarian")
    spine = CourseSpineLoader("curriculum/spines").load("hungarian")

    lookup = playable_unit_lookup(course)

    first_playable = course.units[0]
    assert lookup[first_playable.unit_number].id == first_playable.id
    assert set(lookup) == {unit.unit_number or unit.number for unit in course.units}
    planned_only_units = [unit for unit in spine.units if unit.unit_number not in lookup]
    if planned_only_units:
        assert planned_only_units[0].status == "planned"
    else:
        assert len(lookup) == len(spine.units)


def test_unit_data_level_accents_follow_current_theme():
    try:
        theme.setup_theme("light")
        light_a1 = level_accent("A1")
        theme.setup_theme("dark")

        assert level_accent("A1") == theme.SOFT_PURPLE
        assert level_accent("A1") != light_a1
        assert level_accent("unknown") == theme.SOFT_GRAY
    finally:
        theme.setup_theme(theme.DEFAULT_APPEARANCE_MODE)
