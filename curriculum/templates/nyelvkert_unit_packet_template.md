# NyelvKert Unit Packet Template

Use this template for one future user-curated playable unit. Replace every `REPLACE_WITH_...` marker before validation. Do not paste unvalidated content directly into `curriculum/hungarian.json`.

## Human Review Draft

- Unit number: `REPLACE_WITH_UNIT_NUMBER`
- CEFR level: `REPLACE_WITH_CEFR_LEVEL`
- Hungarian title: `REPLACE_WITH_UNIT_TITLE_HU`
- English title: `REPLACE_WITH_UNIT_TITLE_EN`
- Grammar concepts: `REPLACE_WITH_GRAMMAR_CONCEPTS`
- Functional vocabulary frame: `REPLACE_WITH_FUNCTIONAL_VOCABULARY_FRAME`
- Target lemma count: `REPLACE_WITH_TARGET_LEMMA_COUNT`
- Human reviewer: `REPLACE_WITH_REVIEWER_NAME`
- Review status: `draft / needs review / ready for validation`

## Vocabulary Table

| # | Lemma | Part of speech | English gloss | Batch ID | Human review notes |
|---|---|---|---|---|---|
| 1 | REPLACE_WITH_LEMMA | REPLACE_WITH_PART_OF_SPEECH | REPLACE_WITH_ENGLISH_GLOSS | REPLACE_WITH_BATCH_ID | REPLACE_WITH_NOTES |

## NYELVKERT_IMPORT_JSON

```json
{
  "id": "unit_REPLACE_WITH_3_DIGIT_NUMBER",
  "unit_number": 0,
  "number": 0,
  "cefr_level": "REPLACE_WITH_CEFR_LEVEL",
  "title": "REPLACE_WITH_UNIT_TITLE_HU",
  "title_hu": "REPLACE_WITH_UNIT_TITLE_HU",
  "title_en": "REPLACE_WITH_UNIT_TITLE_EN",
  "description": "REPLACE_WITH_SHORT_DESCRIPTION",
  "grammar_focus": [
    "REPLACE_WITH_GRAMMAR_CONCEPT"
  ],
  "grammar_concepts": [
    "REPLACE_WITH_GRAMMAR_CONCEPT"
  ],
  "grammar_outcome": "REPLACE_WITH_GRAMMAR_OUTCOME",
  "outcome": "REPLACE_WITH_UNIT_OUTCOME",
  "vocabulary_theme": "REPLACE_WITH_VOCABULARY_THEME",
  "vocabulary_frame": "REPLACE_WITH_VOCABULARY_FRAME",
  "functional_vocabulary_frame": "REPLACE_WITH_FUNCTIONAL_VOCABULARY_FRAME",
  "target_lemma_count": 0,
  "status": "draft_playable",
  "placeholder": false,
  "content_source": "user_curated",
  "proper_name_examples": [],
  "unlock_requirements": {
    "type": "open"
  },
  "all_lessons_available": true,
  "unit_test_locked_until_ready": true,
  "unit_test_lesson_id": "unit_REPLACE_WITH_3_DIGIT_NUMBER_test",
  "unit_test_unlock_requirements": {
    "required_lessons": [
      "unit_REPLACE_WITH_3_DIGIT_NUMBER_lesson_001",
      "unit_REPLACE_WITH_3_DIGIT_NUMBER_lesson_002",
      "unit_REPLACE_WITH_3_DIGIT_NUMBER_lesson_003",
      "unit_REPLACE_WITH_3_DIGIT_NUMBER_lesson_004",
      "unit_REPLACE_WITH_3_DIGIT_NUMBER_lesson_005",
      "unit_REPLACE_WITH_3_DIGIT_NUMBER_lesson_006",
      "unit_REPLACE_WITH_3_DIGIT_NUMBER_lesson_007"
    ]
  },
  "lessons": [
    {
      "id": "unit_REPLACE_WITH_3_DIGIT_NUMBER_lesson_001",
      "unit_id": "unit_REPLACE_WITH_3_DIGIT_NUMBER",
      "lesson_number": 1,
      "sequence_order": 1,
      "title": "Grammar",
      "lesson_type": "grammar",
      "summary": "REPLACE_WITH_GRAMMAR_SUMMARY",
      "available_when_unit_unlocked": true,
      "required_for_unit_test": true,
      "affects_progression": true,
      "placeholder": false,
      "grammar_explanation": "REPLACE_WITH_GRAMMAR_EXPLANATION",
      "grammar_blocks": [],
      "grammar_examples": [],
      "mini_check": null,
      "vocabulary": [],
      "reading_items": [],
      "listening_items": [],
      "writing_prompts": [],
      "speaking_prompts": [],
      "quiz": []
    },
    {
      "id": "unit_REPLACE_WITH_3_DIGIT_NUMBER_lesson_002",
      "unit_id": "unit_REPLACE_WITH_3_DIGIT_NUMBER",
      "lesson_number": 2,
      "sequence_order": 2,
      "title": "Vocab Sets",
      "lesson_type": "vocabulary",
      "summary": "REPLACE_WITH_VOCABULARY_SUMMARY",
      "available_when_unit_unlocked": true,
      "required_for_unit_test": true,
      "affects_progression": true,
      "placeholder": false,
      "grammar_explanation": "",
      "grammar_blocks": [],
      "grammar_examples": [],
      "mini_check": null,
      "vocabulary": [],
      "reading_items": [],
      "listening_items": [],
      "writing_prompts": [],
      "speaking_prompts": [],
      "quiz": []
    },
    {
      "id": "unit_REPLACE_WITH_3_DIGIT_NUMBER_lesson_003",
      "unit_id": "unit_REPLACE_WITH_3_DIGIT_NUMBER",
      "lesson_number": 3,
      "sequence_order": 3,
      "title": "Reading Practice",
      "lesson_type": "reading",
      "summary": "REPLACE_WITH_READING_SUMMARY",
      "available_when_unit_unlocked": true,
      "required_for_unit_test": true,
      "affects_progression": true,
      "placeholder": false,
      "grammar_explanation": "",
      "grammar_blocks": [],
      "grammar_examples": [],
      "mini_check": null,
      "vocabulary": [],
      "reading_items": [],
      "listening_items": [],
      "writing_prompts": [],
      "speaking_prompts": [],
      "quiz": []
    },
    {
      "id": "unit_REPLACE_WITH_3_DIGIT_NUMBER_lesson_004",
      "unit_id": "unit_REPLACE_WITH_3_DIGIT_NUMBER",
      "lesson_number": 4,
      "sequence_order": 4,
      "title": "Listening Practice",
      "lesson_type": "listening",
      "summary": "REPLACE_WITH_LISTENING_SUMMARY",
      "available_when_unit_unlocked": true,
      "required_for_unit_test": true,
      "affects_progression": true,
      "placeholder": false,
      "grammar_explanation": "",
      "grammar_blocks": [],
      "grammar_examples": [],
      "mini_check": null,
      "vocabulary": [],
      "reading_items": [],
      "listening_items": [],
      "writing_prompts": [],
      "speaking_prompts": [],
      "quiz": []
    },
    {
      "id": "unit_REPLACE_WITH_3_DIGIT_NUMBER_lesson_005",
      "unit_id": "unit_REPLACE_WITH_3_DIGIT_NUMBER",
      "lesson_number": 5,
      "sequence_order": 5,
      "title": "Writing",
      "lesson_type": "writing",
      "summary": "REPLACE_WITH_WRITING_SUMMARY",
      "available_when_unit_unlocked": true,
      "required_for_unit_test": true,
      "affects_progression": true,
      "placeholder": false,
      "grammar_explanation": "",
      "grammar_blocks": [],
      "grammar_examples": [],
      "mini_check": null,
      "vocabulary": [],
      "reading_items": [],
      "listening_items": [],
      "writing_prompts": [],
      "speaking_prompts": [],
      "quiz": []
    },
    {
      "id": "unit_REPLACE_WITH_3_DIGIT_NUMBER_lesson_006",
      "unit_id": "unit_REPLACE_WITH_3_DIGIT_NUMBER",
      "lesson_number": 6,
      "sequence_order": 6,
      "title": "Speaking",
      "lesson_type": "speaking",
      "summary": "REPLACE_WITH_SPEAKING_SUMMARY",
      "available_when_unit_unlocked": true,
      "required_for_unit_test": true,
      "affects_progression": true,
      "placeholder": false,
      "grammar_explanation": "",
      "grammar_blocks": [],
      "grammar_examples": [],
      "mini_check": null,
      "vocabulary": [],
      "reading_items": [],
      "listening_items": [],
      "writing_prompts": [],
      "speaking_prompts": [],
      "quiz": []
    },
    {
      "id": "unit_REPLACE_WITH_3_DIGIT_NUMBER_lesson_007",
      "unit_id": "unit_REPLACE_WITH_3_DIGIT_NUMBER",
      "lesson_number": 7,
      "sequence_order": 7,
      "title": "Mixed Review + Unit Test Prep",
      "lesson_type": "mixed_review",
      "summary": "REPLACE_WITH_MIXED_REVIEW_SUMMARY",
      "available_when_unit_unlocked": true,
      "required_for_unit_test": true,
      "affects_progression": true,
      "placeholder": false,
      "grammar_explanation": "",
      "grammar_blocks": [],
      "grammar_examples": [],
      "mini_check": null,
      "vocabulary": [],
      "reading_items": [],
      "listening_items": [],
      "writing_prompts": [],
      "speaking_prompts": [],
      "quiz": []
    }
  ],
  "unit_vocabulary": [],
  "unit_test": {
    "id": "unit_REPLACE_WITH_3_DIGIT_NUMBER_test",
    "lesson_number": 8,
    "lesson_type": "unit_test",
    "title": "Unit Test",
    "summary": "REPLACE_WITH_UNIT_TEST_SUMMARY",
    "passing_score": 90,
    "target_question_count": 25,
    "actual_question_count": 0,
    "difficulty_target": 8,
    "placeholder": false,
    "status": "draft_playable",
    "questions": [],
    "writing_prompts": [],
    "speaking_prompts": []
  }
}
```

## QA Checklist

- [ ] The JSON contains exactly one unit object.
- [ ] The unit uses 7 study lessons plus a separate `unit_test`.
- [ ] Lessons 1-7 are available when the unit is unlocked.
- [ ] Lesson 8 is only in `unit_test`.
- [ ] `target_lemma_count` matches `unit_vocabulary`.
- [ ] Proper names are listed in `proper_name_examples` and are not target lemmas.
- [ ] Lesson 3 has 4 readings with `text_hu` and answer-keyed questions.
- [ ] Lesson 4 has 4 TTS-ready listening scripts with `script_hu`.
- [ ] Lesson 5 exact-match writing prompts hide expected outputs before attempt.
- [ ] Lesson 5 AI-rubric writing prompts may use empty `accepted_answers` and `expected_outputs`, but include rubric, grammar feedback, and spelling feedback guidance.
- [ ] Lesson 6 speaking prompts do not allow raw audio upload.
- [ ] Lesson 7 has a 10-question mini quiz.
- [ ] The Unit Test has 25 questions, `passing_score` 90, and `difficulty_target` 8.

## Human Review Flags

- Grammar concerns:
- Vocabulary concerns:
- Reading concerns:
- Listening/TTS concerns:
- Writing answer visibility concerns:
- Speaking/pronunciation concerns:
- Unit test concerns:
- API keys or private data accidentally included:
