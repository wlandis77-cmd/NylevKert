from __future__ import annotations

import asyncio
import hashlib
import logging
import re
import time
from pathlib import Path

PERF_LOGGER = logging.getLogger("nyelvkert.performance")


class TTSUnavailableError(RuntimeError):
    pass


class TTSService:
    DEFAULT_VOICES = ["hu-HU-NoemiNeural", "hu-HU-TamasNeural"]
    SUPPORTED_SPEEDS = (0.5, 0.75, 1.0)

    def __init__(self, cache_dir: Path | str = "app/assets/audio_cache") -> None:
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def generate_tts_audio(
        self,
        text: str,
        voice: str = "hu-HU-NoemiNeural",
        cache_key: str = "",
        speed: float = 1.0,
    ) -> Path:
        started = time.perf_counter()
        raw_text = text.strip()
        spoken_text = self._spoken_text(text)
        if not spoken_text:
            raise ValueError("Cannot generate audio for empty text.")
        normalized_speed = self._normalize_speed(speed)
        rate = self._edge_rate_for_speed(normalized_speed)
        filename = self._filename(spoken_text, voice, cache_key, normalized_speed)
        path = self.cache_dir / filename
        if path.exists() and path.stat().st_size > 0:
            PERF_LOGGER.info("TTS cache hit for '%s' in %.3fs", cache_key or "inline", time.perf_counter() - started)
            return path
        try:
            import edge_tts  # type: ignore
        except Exception as exc:
            raise TTSUnavailableError("edge-tts is not installed. Install requirements to enable Hungarian TTS.") from exc
        try:
            asyncio.run(self._save_edge_audio(spoken_text, voice, path, rate))
        except Exception as exc:
            legacy_path = self._legacy_cache_path(raw_text, spoken_text, voice, cache_key, normalized_speed)
            if legacy_path is not None:
                PERF_LOGGER.info("TTS legacy cache hit for '%s' in %.3fs", cache_key or "inline", time.perf_counter() - started)
                return legacy_path
            if voice != self.DEFAULT_VOICES[-1]:
                fallback_voice = self.DEFAULT_VOICES[-1]
                fallback_path = self.cache_dir / self._filename(spoken_text, fallback_voice, cache_key, normalized_speed)
                try:
                    asyncio.run(self._save_edge_audio(spoken_text, fallback_voice, fallback_path, rate))
                    PERF_LOGGER.info(
                        "TTS fallback generation for '%s' completed in %.3fs",
                        cache_key or "inline",
                        time.perf_counter() - started,
                    )
                    return fallback_path
                except Exception:
                    fallback_legacy_path = self._legacy_cache_path(
                        raw_text,
                        spoken_text,
                        fallback_voice,
                        cache_key,
                        normalized_speed,
                    )
                    if fallback_legacy_path is not None:
                        PERF_LOGGER.info(
                            "TTS fallback legacy cache hit for '%s' in %.3fs",
                            cache_key or "inline",
                            time.perf_counter() - started,
                        )
                        return fallback_legacy_path
            raise TTSUnavailableError(
                "Online Hungarian TTS is unavailable right now. Check your internet connection and try again. "
                "Previously cached audio can still play."
            ) from None
        PERF_LOGGER.info("TTS generation for '%s' completed in %.3fs", cache_key or "inline", time.perf_counter() - started)
        return path

    async def _save_edge_audio(self, text: str, voice: str, path: Path, rate: str) -> None:
        import edge_tts  # type: ignore

        communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate)
        await communicate.save(str(path))

    def _filename(self, text: str, voice: str, cache_key: str, speed: float = 1.0) -> str:
        readable = re.sub(r"[^a-zA-Z0-9]+", "_", (cache_key or text)[:40]).strip("_").lower() or "tts"
        normalized_speed = self._normalize_speed(speed)
        digest_basis = f"{voice}\n{text}"
        if normalized_speed != 1.0:
            digest_basis = f"{digest_basis}\nspeed={normalized_speed:.2f}"
            readable = f"{readable}_{str(f'{normalized_speed:.2f}').replace('.', '_')}x"
        digest = hashlib.sha256(digest_basis.encode("utf-8")).hexdigest()[:16]
        return f"{readable}_{digest}.mp3"

    def _normalize_speed(self, speed: float) -> float:
        try:
            value = float(speed)
        except (TypeError, ValueError) as exc:
            raise ValueError("Playback speed must be 0.50, 0.75, or 1.00.") from exc
        for supported in self.SUPPORTED_SPEEDS:
            if abs(value - supported) < 0.001:
                return supported
        raise ValueError("Playback speed must be 0.50, 0.75, or 1.00.")

    def _edge_rate_for_speed(self, speed: float) -> str:
        normalized_speed = self._normalize_speed(speed)
        percent = round((normalized_speed - 1.0) * 100)
        return f"{percent:+d}%"

    def _spoken_text(self, text: str) -> str:
        spoken_text = text.strip()
        if not spoken_text:
            return ""
        if re.search(r"[.!?:;]$", spoken_text):
            return spoken_text
        return f"{spoken_text}."

    def _legacy_cache_path(
        self,
        raw_text: str,
        spoken_text: str,
        voice: str,
        cache_key: str,
        speed: float,
    ) -> Path | None:
        if not raw_text or raw_text == spoken_text:
            return None
        legacy_path = self.cache_dir / self._filename(raw_text, voice, cache_key, speed)
        if legacy_path.exists() and legacy_path.stat().st_size > 0:
            return legacy_path
        return None


def generate_tts_audio(
    text: str,
    voice: str = "hu-HU-NoemiNeural",
    cache_key: str = "",
    speed: float = 1.0,
) -> Path:
    return TTSService().generate_tts_audio(text=text, voice=voice, cache_key=cache_key, speed=speed)
