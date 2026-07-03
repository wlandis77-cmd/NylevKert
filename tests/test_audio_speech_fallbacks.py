from pathlib import Path
import sys
import types

import pytest

from app.audio.playback import PlaybackService
from app.audio.recorder import RecordingService, RecordingUnavailableError
from app.audio.transcriber import TranscriptionService
from app.audio.tts import TTSService, TTSUnavailableError
from app.gui.app import NyelvKertApp


def test_transcriber_status_mentions_lazy_model_loading(monkeypatch):
    service = TranscriptionService("tiny")
    monkeypatch.setattr(service, "available", lambda: True)

    assert "loads on first use" in service.status_message()


def test_missing_hf_token_is_not_required(monkeypatch):
    monkeypatch.delenv("HF_TOKEN", raising=False)
    service = TranscriptionService("tiny")

    assert service.model_size == "tiny"


def test_playback_stop_is_harmless_without_active_audio():
    service = PlaybackService()

    service.stop()
    assert service.is_playing() is False


def test_playback_cancel_invalidates_pending_generation():
    service = PlaybackService()

    request_id = service.begin_request()
    assert service.is_current_request(request_id) is True

    service.cancel_pending()

    assert service.is_current_request(request_id) is False


def test_tts_speed_rates_are_edge_tts_compatible(tmp_path):
    service = TTSService(tmp_path)

    assert service._edge_rate_for_speed(0.5) == "-50%"
    assert service._edge_rate_for_speed(0.75) == "-25%"
    assert service._edge_rate_for_speed(1.0) == "+0%"
    with pytest.raises(ValueError, match="Playback speed"):
        service._edge_rate_for_speed(0.9)


def test_tts_cache_separates_slow_audio_without_changing_default_filename(tmp_path):
    service = TTSService(tmp_path)

    default_name = service._filename("Szia!", "hu-HU-NoemiNeural", "listen_1")
    explicit_default_name = service._filename("Szia!", "hu-HU-NoemiNeural", "listen_1", 1.0)
    slow_name = service._filename("Szia!", "hu-HU-NoemiNeural", "listen_1", 0.5)

    assert explicit_default_name == default_name
    assert slow_name != default_name
    assert "_0_50x_" in slow_name


def test_tts_generation_passes_selected_speed_rate(tmp_path, monkeypatch):
    service = TTSService(tmp_path)
    calls = []

    async def fake_save_edge_audio(text, voice, path, rate):
        calls.append((text, voice, path.name, rate))
        path.write_bytes(b"fake mp3")

    monkeypatch.setitem(sys.modules, "edge_tts", types.ModuleType("edge_tts"))
    monkeypatch.setattr(service, "_save_edge_audio", fake_save_edge_audio)

    path = service.generate_tts_audio("Szia!", cache_key="listen_1", speed=0.75)

    assert path.exists()
    assert calls == [("Szia!", "hu-HU-NoemiNeural", path.name, "-25%")]


def test_tts_generation_adds_sentence_boundary_to_bare_words(tmp_path, monkeypatch):
    service = TTSService(tmp_path)
    calls = []

    async def fake_save_edge_audio(text, voice, path, rate):
        calls.append((text, voice, path.name, rate))
        path.write_bytes(b"fake mp3")

    monkeypatch.setitem(sys.modules, "edge_tts", types.ModuleType("edge_tts"))
    monkeypatch.setattr(service, "_save_edge_audio", fake_save_edge_audio)

    path = service.generate_tts_audio("csin\u00e1l", cache_key="srs_answer_manual", speed=1.0)

    assert path.exists()
    assert calls == [("csin\u00e1l.", "hu-HU-NoemiNeural", path.name, "+0%")]
    assert path.name == service._filename("csin\u00e1l.", "hu-HU-NoemiNeural", "srs_answer_manual")


def test_tts_generation_uses_legacy_cache_when_online_generation_fails(tmp_path, monkeypatch):
    service = TTSService(tmp_path)
    legacy_path = tmp_path / service._filename("csin\u00e1l", "hu-HU-NoemiNeural", "srs_answer_manual")
    legacy_path.write_bytes(b"cached mp3")
    calls = []

    async def fake_save_edge_audio(text, voice, path, rate):
        calls.append((text, voice, path.name, rate))
        raise OSError("Cannot connect to host speech.platform.bing.com:443 [getaddrinfo failed]")

    monkeypatch.setitem(sys.modules, "edge_tts", types.ModuleType("edge_tts"))
    monkeypatch.setattr(service, "_save_edge_audio", fake_save_edge_audio)

    path = service.generate_tts_audio("csin\u00e1l", cache_key="srs_answer_manual")

    assert path == legacy_path
    assert calls == [("csin\u00e1l.", "hu-HU-NoemiNeural", service._filename("csin\u00e1l.", "hu-HU-NoemiNeural", "srs_answer_manual"), "+0%")]


def test_tts_network_failure_uses_sanitized_message(tmp_path, monkeypatch):
    service = TTSService(tmp_path)

    async def fake_save_edge_audio(text, voice, path, rate):
        raise OSError("Cannot connect to host speech.platform.bing.com:443 ssl:<SSLContext> [getaddrinfo failed]")

    monkeypatch.setitem(sys.modules, "edge_tts", types.ModuleType("edge_tts"))
    monkeypatch.setattr(service, "_save_edge_audio", fake_save_edge_audio)

    with pytest.raises(TTSUnavailableError) as exc_info:
        service.generate_tts_audio("csin\u00e1l", cache_key="srs_answer_manual")

    message = str(exc_info.value)
    assert "Online Hungarian TTS is unavailable" in message
    assert "speech.platform.bing.com" not in message
    assert "SSLContext" not in message


def test_gui_audio_error_message_sanitizes_network_failure():
    exc = RuntimeError(
        "TTS generation failed: Cannot connect to host speech.platform.bing.com:443 "
        "ssl:<ssl.SSLContext object> [getaddrinfo failed]"
    )

    message = NyelvKertApp._audio_error_message(object(), exc)

    assert message == "Online Hungarian TTS is unavailable right now. Check your internet connection and try again."
    assert NyelvKertApp._should_show_audio_warning(object(), exc) is False


def test_recording_service_defaults_to_manual_stop_without_silence_autostop():
    service = RecordingService()

    assert hasattr(service, "start_recording")
    assert hasattr(service, "stop_recording")
    assert service.auto_stop_on_silence is False
    assert service.max_duration_seconds == 120.0


def test_recording_start_fails_gracefully_without_audio_dependencies(monkeypatch):
    service = RecordingService()
    monkeypatch.setattr(service, "available", lambda: False)

    with pytest.raises(RecordingUnavailableError, match="Install sounddevice"):
        service.start_recording()


def test_recording_stop_is_manual_and_reports_when_not_recording():
    service = RecordingService()

    with pytest.raises(RecordingUnavailableError, match="No recording is in progress"):
        service.stop_recording()


def test_speaking_view_uses_manual_start_stop_controls():
    source = Path("app/gui/lesson_view.py").read_text(encoding="utf-8")

    assert "Start Recording" in source
    assert "Stop Recording" in source
    assert "record_to_temp_wav(4.0)" not in source
