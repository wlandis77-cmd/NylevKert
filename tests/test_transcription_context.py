from types import SimpleNamespace

from app.audio.transcriber import TranscriptionService
from app.core.curriculum_loader import CurriculumLoader
from app.core.transcription_context import TranscriptionContext, build_transcription_prompt
from app.core.transcription_context_builder import build_transcription_context


def test_build_transcription_context_from_placeholder_speaking_activity():
    course = CurriculumLoader("curriculum").load("hungarian")
    unit = course.units[0]
    lesson = unit.lessons[5]
    activity = lesson.speaking_prompts[0]

    context = build_transcription_context(course, unit, lesson, activity)

    assert context.language_name == "Hungarian"
    assert context.language_code == "hu"
    assert context.target_text
    assert context.unit_vocabulary
    assert set(context.vocab_tags).issubset(set(context.unit_vocabulary))
    assert context.speaking_mode == "read_aloud"


def test_transcription_context_handles_missing_optional_fields():
    context = build_transcription_context(None, None, None, {"id": "draft_speaking"})

    assert context.language_code == "hu"
    assert context.language_name == "Hungarian"
    assert context.activity_id == "draft_speaking"
    assert context.target_text is None
    assert context.accepted_answers == []


def test_transcription_prompt_is_concise():
    repeated_vocab = ["szia"] * 20 + [f"szo{i}" for i in range(100)]
    context = TranscriptionContext(unit_vocabulary=repeated_vocab, max_prompt_terms=80)

    prompt = build_transcription_prompt(context, max_chars=350)

    assert len(prompt) <= 350
    assert prompt.count("szia") == 1
    assert "Relevant vocabulary:" in prompt


def test_transcription_service_accepts_context_without_backend_failure(monkeypatch, tmp_path):
    calls = {}

    class FakeSegment:
        start = 0.0
        end = 1.0
        text = " szia."
        avg_logprob = -0.1
        no_speech_prob = 0.01

    class FakeModel:
        def transcribe(self, audio_path, **kwargs):
            calls["audio_path"] = audio_path
            calls["kwargs"] = kwargs
            return [FakeSegment()], SimpleNamespace(language="hu", duration=1.0)

    audio_path = tmp_path / "sample.wav"
    audio_path.write_bytes(b"fake wav")
    service = TranscriptionService("tiny")
    service._model = FakeModel()
    monkeypatch.setattr(service, "available", lambda: True)

    context = TranscriptionContext(target_text="szia.", unit_vocabulary=["szia"])
    result = service.transcribe(audio_path, context=context)

    assert result.text == "szia."
    assert result.language == "hu"
    assert result.context_used is True
    assert result.provider == "faster-whisper"
    assert calls["kwargs"]["language"] == "hu"
    assert "initial_prompt" in calls["kwargs"]


def test_playable_curriculum_still_loads():
    course = CurriculumLoader("curriculum").load("hungarian")

    assert len(course.units) == 168
    assert course.units[0].status == "draft_playable"
    assert course.units[0].lessons[5].speaking_prompts
