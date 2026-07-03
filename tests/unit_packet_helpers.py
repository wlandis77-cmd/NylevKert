from __future__ import annotations

import copy
import json
import shutil
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]


def make_valid_packet(unit_number: int = 3) -> dict[str, Any]:
    unit_id = f"unit_{unit_number:03d}"
    target_count = 43 if unit_number == 3 else 30
    vocab = [_vocab_item(unit_id, index) for index in range(1, target_count + 1)]
    return {
        "id": unit_id,
        "unit_number": unit_number,
        "number": unit_number,
        "cefr_level": "A1",
        "title": "Test Packet Unit",
        "title_hu": "Test Packet Unit",
        "title_en": "Test Packet Unit",
        "description": "Synthetic packet used by automated tests.",
        "grammar_focus": ["A1 planned grammar concept 03A", "A1 planned grammar concept 03B"],
        "grammar_concepts": ["A1 planned grammar concept 03A", "A1 planned grammar concept 03B"],
        "grammar_outcome": "Learner can use the planned A1 unit 03 grammar outcome in controlled practice.",
        "outcome": "Learner can use the planned A1 unit 03 grammar outcome in controlled practice.",
        "vocabulary_theme": "A1 functional vocabulary frame 03",
        "vocabulary_frame": "A1 functional vocabulary frame 03",
        "functional_vocabulary_frame": "A1 functional vocabulary frame 03",
        "target_lemma_count": target_count,
        "status": "draft_playable",
        "placeholder": False,
        "content_source": "user_curated",
        "proper_name_examples": ["TEST_NAME_NOT_A_TARGET"],
        "unlock_requirements": {"type": "open"},
        "all_lessons_available": True,
        "unit_test_locked_until_ready": True,
        "unit_test_lesson_id": f"{unit_id}_test",
        "unit_test_unlock_requirements": {
            "required_lessons": [f"{unit_id}_lesson_{index:03d}" for index in range(1, 8)]
        },
        "lessons": [
            _lesson(unit_id, 1, "Grammar", "grammar", grammar_explanation="Synthetic grammar explanation."),
            _lesson(unit_id, 2, "Vocab Sets", "vocabulary", vocabulary=copy.deepcopy(vocab)),
            _lesson(unit_id, 3, "Reading Practice", "reading", reading_items=[_reading(index) for index in range(1, 5)]),
            _lesson(unit_id, 4, "Listening Practice", "listening", listening_items=[_listening(index) for index in range(1, 5)]),
            _lesson(unit_id, 5, "Writing", "writing", writing_prompts=[_writing(index) for index in range(1, 6)]),
            _lesson(unit_id, 6, "Speaking", "speaking", speaking_prompts=[_speaking(index) for index in range(1, 5)]),
            _lesson(unit_id, 7, "Mixed Review + Unit Test Prep", "mixed_review", quiz=[_question(f"quiz_{index:03d}") for index in range(1, 11)]),
        ],
        "unit_vocabulary": vocab,
        "unit_test": {
            "id": f"{unit_id}_test",
            "lesson_number": 8,
            "lesson_type": "unit_test",
            "title": "Unit Test",
            "summary": "Synthetic unit test.",
            "passing_score": 90,
            "target_question_count": 25,
            "actual_question_count": 25,
            "difficulty_target": 8,
            "placeholder": False,
            "status": "draft_playable",
            "questions": [_question(f"test_{index:03d}", skill="unit_test", difficulty=8) for index in range(1, 26)],
            "writing_prompts": [],
            "speaking_prompts": [],
        },
    }


def write_packet_file(tmp_path: Path, packet: dict[str, Any], *, markdown: bool = True) -> Path:
    path = tmp_path / ("packet.md" if markdown else "packet.json")
    text = json.dumps(packet, ensure_ascii=False, indent=2)
    if markdown:
        text = f"Human review notes.\n\nNYELVKERT_IMPORT_JSON\n\n```json\n{text}\n```\n"
    path.write_text(text, encoding="utf-8")
    return path


def copy_curriculum_files(tmp_path: Path) -> tuple[Path, Path, Path]:
    curriculum_path = tmp_path / "hungarian.json"
    spine_dir = tmp_path / "spines"
    spine_dir.mkdir()
    spine_path = spine_dir / "hungarian_spine.json"
    backup_dir = tmp_path / "backups" / "curriculum"
    shutil.copy2(ROOT / "curriculum" / "hungarian.json", curriculum_path)
    shutil.copy2(ROOT / "curriculum" / "spines" / "hungarian_spine.json", spine_path)
    return curriculum_path, spine_path, backup_dir


def _lesson(unit_id: str, number: int, title: str, lesson_type: str, **overrides: Any) -> dict[str, Any]:
    lesson = {
        "id": f"{unit_id}_lesson_{number:03d}",
        "unit_id": unit_id,
        "lesson_number": number,
        "sequence_order": number,
        "title": title,
        "lesson_type": lesson_type,
        "summary": f"Synthetic {lesson_type} lesson.",
        "available_when_unit_unlocked": True,
        "required_for_unit_test": True,
        "affects_progression": True,
        "placeholder": False,
        "grammar_explanation": "",
        "grammar_blocks": [],
        "grammar_examples": [],
        "mini_check": None,
        "vocabulary": [],
        "reading_items": [],
        "listening_items": [],
        "writing_prompts": [],
        "speaking_prompts": [],
        "quiz": [],
    }
    lesson.update(overrides)
    return lesson


def _vocab_item(unit_id: str, index: int) -> dict[str, Any]:
    lemma = f"TEST_LEMMA_{index:03d}"
    return {
        "id": f"u3_vocab_{index:03d}",
        "unit_id": unit_id,
        "lesson_id": f"{unit_id}_lesson_002",
        "batch_id": f"test_batch_{((index - 1) // 10) + 1}",
        "lemma": lemma,
        "display_form": lemma,
        "hungarian": lemma,
        "part_of_speech": "test_part",
        "english": f"test gloss {index}",
        "english_gloss": f"test gloss {index}",
        "functional_role": "test role",
        "example_hungarian": "",
        "example_english": "",
        "tags": ["target_lemma", unit_id],
        "status": "draft_playable",
    }


def _reading(index: int) -> dict[str, Any]:
    return {
        "id": f"test_reading_{index:03d}",
        "title": f"Test Reading {index}",
        "format": "controlled_text",
        "text_hu": f"TEST_READING_HU_{index}",
        "text_en": None,
        "target_vocab_ids": [],
        "questions": [_question(f"reading_{index:03d}")],
    }


def _listening(index: int) -> dict[str, Any]:
    return {
        "id": f"test_listening_{index:03d}",
        "title": f"Test Listening {index}",
        "audio_format": "tts_script",
        "approx_duration_seconds": 10,
        "speaker_labels": [],
        "script_hu": f"TEST_SCRIPT_HU_{index}",
        "tts_ready": True,
        "audio_file": None,
        "pronunciation_focus": "test focus",
        "questions": [_question(f"listening_{index:03d}")],
    }


def _writing(index: int) -> dict[str, Any]:
    return {
        "id": f"test_writing_{index:03d}",
        "prompt_type": "short_production",
        "prompt": f"Produce the requested synthetic form {index}.",
        "prompt_en": f"Produce the requested synthetic form {index}.",
        "student_instruction": "Write in Hungarian.",
        "production_language": "hu",
        "target_length": "short",
        "required_grammar": [],
        "required_vocabulary": [],
        "accepted_answers": [f"TEST_OUTPUT_{index:03d}"],
        "expected_outputs": [f"TEST_OUTPUT_{index:03d}"],
        "rubric_notes": "Synthetic test rubric.",
        "challenge_option": "",
        "show_answer_before_attempt": False,
    }


def make_ai_rubric_writing_prompt(index: int = 1) -> dict[str, Any]:
    return {
        "id": f"test_ai_writing_{index:03d}",
        "prompt_type": "open_ended_ai_rubric",
        "prompt": "Write a short message in Hungarian about where you are.",
        "prompt_en": "Write a short message in Hungarian about where you are.",
        "student_instruction": "Use full Hungarian sentences.",
        "production_language": "hu",
        "target_length": "2-3 sentences",
        "required_grammar": ["-ban/-ben location suffix"],
        "required_vocabulary": ["iskola"],
        "accepted_answers": [],
        "expected_outputs": [],
        "rubric_notes": (
            "AI Grading Rubric:\n"
            "Pass only if the response answers the prompt in understandable Hungarian and uses the target structure correctly.\n"
            "Grammar Feedback Guidance:\n"
            "Always explain any issue with the required grammar or target structure.\n"
            "Spelling Feedback Guidance:\n"
            "Always flag misspelled Hungarian words and missing accents."
        ),
        "challenge_option": "",
        "show_answer_before_attempt": False,
    }


def _speaking(index: int) -> dict[str, Any]:
    return {
        "id": f"test_speaking_{index:03d}",
        "type": "speaking",
        "speaking_mode": "read_aloud",
        "prompt": f"Read the synthetic target {index}.",
        "prompt_en": f"Read the synthetic target {index}.",
        "student_instruction": "Speak clearly.",
        "target_text": f"TEST_TARGET_{index:03d}",
        "target_text_hu": f"TEST_TARGET_{index:03d}",
        "accepted_answers": [f"TEST_TARGET_{index:03d}"],
        "acceptable_variants": [f"TEST_TARGET_{index:03d}"],
        "target_speaking_time_seconds": 5,
        "required_grammar": [],
        "required_vocabulary": [],
        "pronunciation_focus": "synthetic focus",
        "transcription_hint": "synthetic hint",
        "feedback_notes": "synthetic feedback",
        "grammar_tags": [],
        "vocab_tags": [],
        "passing_score": 75,
        "pass_threshold": 75,
        "raw_audio_upload_allowed": False,
    }


def _question(qid: str, *, skill: str = "mixed_review", difficulty: int = 5) -> dict[str, Any]:
    answer = f"{qid}_choice_a"
    return {
        "id": f"q_{qid}",
        "question_type": "multiple_choice",
        "type": "multiple_choice",
        "prompt": f"Synthetic question {qid}?",
        "choices": [
            answer,
            f"{qid}_choice_b",
            f"{qid}_choice_c",
            f"{qid}_choice_d",
        ],
        "correct_answer": answer,
        "answer": answer,
        "accepted_answers": [answer],
        "explanation": "Synthetic explanation.",
        "skill": skill,
        "grammar_tags": ["test_grammar"],
        "vocab_tags": ["test_vocab"],
        "difficulty": difficulty,
        "points": 1,
        "grading_notes": "",
    }
