from app.core.curriculum_loader import CurriculumLoader
from app.core.curriculum_validation import validate_course_spine, validate_playable_course, validate_playable_course_data
from app.core.spine import CourseSpineLoader


def test_hungarian_spine_has_168_units():
    spine = CourseSpineLoader("curriculum/spines").load("hungarian")

    report = validate_course_spine(spine)

    assert report.ok, report.errors
    assert len(spine.units) == 168


def test_hungarian_spine_total_lemmas_is_5000():
    spine = CourseSpineLoader("curriculum/spines").load("hungarian")

    assert sum(unit.target_lemma_count for unit in spine.units) == 5000


def test_hungarian_spine_unit_numbers_are_contiguous():
    spine = CourseSpineLoader("curriculum/spines").load("hungarian")

    assert [unit.unit_number for unit in spine.units] == list(range(1, 169))


def test_playable_draft_curriculum_loads():
    course = CurriculumLoader("curriculum").load("hungarian")
    report = validate_playable_course(course)

    assert report.ok, report.errors
    assert course.placeholder_content is False
    assert len(course.units) == 168
    assert all(unit.status == "draft_playable" for unit in course.units)
    assert all(len(unit.lessons) == 7 for unit in course.units)


def test_spine_still_has_168_units_and_5000_lemmas():
    spine = CourseSpineLoader("curriculum/spines").load("hungarian")

    assert len(spine.units) == 168
    assert sum(unit.target_lemma_count for unit in spine.units) == 5000
    playable_numbers = {
        unit.unit_number or unit.number
        for unit in CurriculumLoader("curriculum").load("hungarian").units
    }
    for unit in spine.units:
        expected_status = "draft_playable" if unit.unit_number in playable_numbers else "planned"
        assert unit.status == expected_status


def test_missing_activity_lists_do_not_crash_validation():
    data = {
        "course_id": "draft",
        "units": [
            {
                "id": "unit_1",
                "lessons": [
                    {
                        "id": "lesson_1",
                    }
                ],
            }
        ],
    }

    report = validate_playable_course_data(data)

    assert report.ok
    assert any("lesson has no activities" in warning for warning in report.warnings)
