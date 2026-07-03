from __future__ import annotations

import threading
import time
import tempfile
from pathlib import Path

from app.identity import APP_SLUG


class RecordingUnavailableError(RuntimeError):
    pass


class RecordingService:
    DEFAULT_MAX_DURATION_SECONDS = 120.0

    def __init__(self, sample_rate: int = 16000, channels: int = 1, max_duration_seconds: float = DEFAULT_MAX_DURATION_SECONDS) -> None:
        self.sample_rate = sample_rate
        self.channels = channels
        self.max_duration_seconds = max_duration_seconds
        self.auto_stop_on_silence = False
        self._lock = threading.RLock()
        self._stream = None
        self._chunks: list[object] = []
        self._started_at: float | None = None

    def available(self) -> bool:
        try:
            import sounddevice  # noqa: F401  # type: ignore
            import soundfile  # noqa: F401  # type: ignore

            return True
        except Exception:
            return False

    def status_message(self) -> str:
        if self.available():
            return "Microphone recording is available."
        return "Install sounddevice and soundfile to enable microphone recording."

    def is_recording(self) -> bool:
        with self._lock:
            return self._stream is not None

    def start_recording(self, max_duration_seconds: float | None = None) -> None:
        if not self.available():
            raise RecordingUnavailableError(self.status_message())
        duration = self.max_duration_seconds if max_duration_seconds is None else float(max_duration_seconds)
        if duration <= 0:
            raise RecordingUnavailableError("Recording maximum duration must be greater than zero.")
        try:
            import sounddevice as sd  # type: ignore

            with self._lock:
                if self._stream is not None:
                    raise RecordingUnavailableError("A recording is already in progress.")
                self._chunks = []

                def callback(indata, frames, time_info, status) -> None:  # noqa: ANN001
                    with self._lock:
                        if self._stream is not None:
                            self._chunks.append(indata.copy())

                stream = sd.InputStream(
                    samplerate=self.sample_rate,
                    channels=self.channels,
                    dtype="float32",
                    callback=callback,
                )
                stream.start()
                self._stream = stream
                self._started_at = time.monotonic()
                self.max_duration_seconds = duration
        except RecordingUnavailableError:
            raise
        except Exception as exc:
            with self._lock:
                self._stream = None
                self._chunks = []
                self._started_at = None
            raise RecordingUnavailableError(f"Microphone recording failed to start: {exc}") from exc

    def stop_recording(self) -> Path:
        with self._lock:
            stream = self._stream
            chunks = list(self._chunks)
            self._stream = None
            self._chunks = []
            self._started_at = None
        if stream is None:
            raise RecordingUnavailableError("No recording is in progress.")

        try:
            stream.stop()
            stream.close()
        except Exception as exc:
            raise RecordingUnavailableError(f"Microphone recording failed to stop: {exc}") from exc

        try:
            import numpy as np  # type: ignore
            import soundfile as sf  # type: ignore
        except Exception as exc:
            raise RecordingUnavailableError(self.status_message()) from exc

        if not chunks:
            raise RecordingUnavailableError("No audio was captured.")
        audio = chunks[0] if len(chunks) == 1 else np.concatenate(chunks, axis=0)
        temp = tempfile.NamedTemporaryFile(prefix=f"{APP_SLUG}_recording_", suffix=".wav", delete=False)
        temp.close()
        try:
            sf.write(temp.name, audio, self.sample_rate)
        except Exception as exc:
            Path(temp.name).unlink(missing_ok=True)
            raise RecordingUnavailableError(f"Microphone recording could not be saved: {exc}") from exc
        return Path(temp.name)

    def record_to_temp_wav(self, duration_seconds: float = 4.0) -> Path:
        if not self.available():
            raise RecordingUnavailableError(self.status_message())
        try:
            import sounddevice as sd  # type: ignore
            import soundfile as sf  # type: ignore

            frames = int(duration_seconds * self.sample_rate)
            audio = sd.rec(frames, samplerate=self.sample_rate, channels=self.channels, dtype="float32")
            sd.wait()
            temp = tempfile.NamedTemporaryFile(prefix=f"{APP_SLUG}_recording_", suffix=".wav", delete=False)
            temp.close()
            sf.write(temp.name, audio, self.sample_rate)
            return Path(temp.name)
        except Exception as exc:
            raise RecordingUnavailableError(f"Microphone recording failed: {exc}") from exc
