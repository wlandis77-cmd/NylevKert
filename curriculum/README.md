# NyelvKert Curriculum Files

NyelvKert separates playable course content from course spine metadata.

## Playable Curriculum

`curriculum/hungarian.json` is the runnable draft playable curriculum used by the current app. It currently contains 20 user-curated Hungarian units, each with seven study lessons plus the Unit Test presented as Lesson 8.

Do not expand this into the full Hungarian course unless that is explicitly requested. Units not present in the playable curriculum remain roadmap/spine metadata only.

The normal unit shape is:

1. Lesson 1: Grammar
2. Lesson 2: Vocab Sets
3. Lesson 3: Reading Practice
4. Lesson 4: Listening Practice
5. Lesson 5: Writing
6. Lesson 6: Speaking
7. Lesson 7: Mixed Review + Unit Test Prep
8. Lesson 8: Unit Test

All playable units are available immediately, so learners can skip around between units. Lessons 1-7 are open inside each playable unit. The Unit Test is locked until required tasks in Lessons 1-7 are complete.

Playable imported units are marked `draft_playable`, `placeholder: false`, and `content_source: user_curated`. They are not final course-quality content.

Each current draft unit has target lemmas, reading texts, TTS-ready listening scripts, writing prompts, speaking prompts, a mini quiz, and a Unit Test.

Real units can later contain 3-5 grammar sections, 4 vocabulary batches, 3-5 reading/listening activities, 5-10 writing/speaking prompts, several mini-quizzes, and one 25-question Unit Test.

## Course Spine

`curriculum/spines/hungarian_spine.json` is a 168-unit roadmap from A1 through B2. It contains metadata only:

- CEFR level
- unit number and ID
- unit type: grammar or mission
- spine ID from the final rebalanced plan
- planned grammar concept slots
- grammar outcome
- functional vocabulary frame
- target lemma count
- difficulty estimate
- Unit Test metadata
- content completeness flags
- status

It does not contain full lesson content, final vocabulary lemmas, final passages, final audio, final writing prompts, final speaking prompts, or final tests.

## Combining Grammar and Vocabulary Spines

The spine is keyed by unit number. Grammar metadata, mission metadata, and vocabulary metadata should be merged by the same unit number. The current file reserves all 168 unit slots and target lemma counts, but keeps the actual content fields as roadmap metadata.

## Adding Real Content Later

When real content is authored:

1. Keep spine metadata in `curriculum/spines/hungarian_spine.json`.
2. Add playable units to `curriculum/hungarian.json` only when they have enough content to run.
3. Mark unit `status` as `draft_playable` or `ready` when appropriate.
4. Keep placeholder and draft content clearly labeled.
5. Do not overwrite user-curated content with generated filler; user-authored/imported replacements are allowed.
6. Do not add API keys, generated audio, progress databases, or local secrets.

## Validation

Use the Python validation utilities in `app/core/curriculum_validation.py`.

Common checks:

```powershell
.\.venv\Scripts\python.exe -m pytest tests\test_curriculum_validation.py
.\.venv\Scripts\python.exe main.py --smoke-test
```

Playable curriculum can intentionally contain zero units after course-content clearing. Each playable unit must have at least one lesson and stable list fields for lesson activities. Empty activity lists are allowed because each lesson type owns different activity fields.

Spine metadata requires unit numbers, CEFR levels, grammar concepts, grammar outcomes, vocabulary frames, positive lemma counts, and Unit Test metadata. Draft/planned units can leave content completeness flags false.

The expected Hungarian spine contains:

- 168 units
- unit numbers 1 through 168
- 82 grammar units and 86 mission/thematic role units
- A1 units 1-40, 600 target lemmas
- A2 units 41-82, 1100 target lemmas
- B1 units 83-125, 1500 target lemmas
- B2 units 126-168, 1800 target lemmas
- 5000 total target lemmas
- future Unit Tests targeting 25 questions, difficulty 8/10, and 90 percent passing
- normal playable units targeting 8 major sections, with Lesson 8 as the Unit Test
