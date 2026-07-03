from __future__ import annotations

import math
import logging
import time
import warnings
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.core.transcription_context import TranscriptionContext, build_transcription_prompt

PERF_LOGGER = logging.getLogger("nyelvkert.performance")


@dataclass(frozen=True)
class TranscriptionResult:
    text: str
    language: str
    duration_seconds: float | None = None
    segments: list[dict[str, Any]] = field(default_factory=list)
    confidence_proxy: float | None = None
    provider: str = "faster-whisper"
    model_size: str = "tiny"
    context_used: bool = False
    warning_messages: list[str] = field(default_factory=list)

    def __str__(self) -> str:
        return self.text


class TranscriptionUnavailableError(RuntimeError):
    pass


class TranscriptionService:
    def __init__(self, model_size: str = "tiny") -> None:
        self.model_size = model_size
        self._model = None

    def available(self) -> bool:
        try:
            import faster_whisper  # noqa: F401  # type: ignore

            return True
        except Exception:
            return False

    def status_message(self) -> str:
        if self.available():
            return f"faster-whisper is available. Model size: {self.model_size}. The model loads on first use."
        return "Install faster-whisper to enable local transcription. The app can still score typed practice."

    def transcribe(
        self,
        audio_path: Path | str,
        context: TranscriptionContext | None = None,
        language: str | None = None,
    ) -> TranscriptionResult:
        if not self.available():
            raise TranscriptionUnavailableError(self.status_message())
        language_code = language or (context.language_code if context else "hu")
        initial_prompt = build_transcription_prompt(context)
        context_used = bool(initial_prompt)
        warning_messages: list[str] = []
        started = time.perf_counter()
        try:
            logging.getLogger("huggingface_hub").setLevel(logging.ERROR)
            with warnings.catch_warnings():
                warnings.filterwarnings("ignore", message=".*HF_TOKEN.*")
                if self._model is None:
                    from faster_whisper import WhisperModel  # type: ignore

                    model_started = time.perf_counter()
                    self._model = WhisperModel(self.model_size, device="cpu", compute_type="int8")
                    PERF_LOGGER.info(
                        "Transcription model initialization (%s) completed in %.3fs",
                        self.model_size,
                        time.perf_counter() - model_started,
                    )
                options: dict[str, Any] = {"language": language_code, "beam_size": 5}
                if initial_prompt:
                    options["initial_prompt"] = initial_prompt
                try:
                    segments, info = self._model.transcribe(str(audio_path), **options)
                except TypeError:
                    if not initial_prompt:
                        raise
                    warning_messages.append("Transcription backend ignored the context prompt.")
                    options.pop("initial_prompt", None)
                    context_used = False
                    segments, info = self._model.transcribe(str(audio_path), **options)
            segment_rows = [_segment_to_dict(segment) for segment in segments]
            text = " ".join(row["text"].strip() for row in segment_rows if row["text"].strip()).strip()
            PERF_LOGGER.info(
                "Transcription request (%s, context=%s) completed in %.3fs",
                self.model_size,
                context_used,
                time.perf_counter() - started,
            )
            return TranscriptionResult(
                text=text,
                language=str(getattr(info, "language", language_code) or language_code),
                duration_seconds=_float_or_none(getattr(info, "duration", None)),
                segments=segment_rows,
                confidence_proxy=_confidence_proxy(segment_rows),
                provider="faster-whisper",
                model_size=self.model_size,
                context_used=context_used,
                warning_messages=warning_messages,
            )
        except Exception as exc:
            raise TranscriptionUnavailableError(
                "Transcription failed. If this is the first run, the speech model may need time to download. "
                f"Details: {exc}"
            ) from exc


def _segment_to_dict(segment: Any) -> dict[str, Any]:
    return {
        "start": _float_or_none(getattr(segment, "start", None)),
        "end": _float_or_none(getattr(segment, "end", None)),
        "text": str(getattr(segment, "text", "") or ""),
        "avg_logprob": _float_or_none(getattr(segment, "avg_logprob", None)),
        "no_speech_prob": _float_or_none(getattr(segment, "no_speech_prob", None)),
    }


def _float_or_none(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _confidence_proxy(segments: list[dict[str, Any]]) -> float | None:
    values: list[float] = []
    for segment in segments:
        avg_logprob = segment.get("avg_logprob")
        if avg_logprob is None:
            continue
        values.append(max(0.0, min(1.0, math.exp(float(avg_logprob)))))
    if not values:
        return None
    return sum(values) / len(values)
