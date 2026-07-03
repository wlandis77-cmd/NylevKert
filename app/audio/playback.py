from __future__ import annotations

import os
import sys
import threading
from pathlib import Path


class PlaybackService:
    def __init__(self) -> None:
        self._request_lock = threading.Lock()
        self._request_generation = 0

    def begin_request(self) -> int:
        with self._request_lock:
            self._request_generation += 1
            return self._request_generation

    def cancel_pending(self) -> int:
        with self._request_lock:
            self._request_generation += 1
            return self._request_generation

    def is_current_request(self, request_id: int) -> bool:
        with self._request_lock:
            return request_id == self._request_generation

    def available(self) -> bool:
        try:
            import pygame  # noqa: F401  # type: ignore

            return True
        except Exception:
            return sys.platform.startswith("win")

    def status_message(self) -> str:
        if self.available():
            if sys.platform.startswith("win"):
                return "Playback is available through pygame or the Windows default player."
            return "Playback is available through pygame."
        return "Install pygame to enable audio playback."

    def play(self, audio_path: Path | str) -> None:
        path = Path(audio_path)
        if not path.exists():
            raise FileNotFoundError(f"Audio file not found: {path}")
        try:
            import pygame  # type: ignore

            if not pygame.mixer.get_init():
                pygame.mixer.init()
            pygame.mixer.music.load(str(path))
            pygame.mixer.music.play()
            return
        except Exception:
            pass
        if sys.platform.startswith("win"):
            os.startfile(str(path))  # type: ignore[attr-defined]
            return
        raise RuntimeError("Audio playback is unavailable. Install pygame or open the cached file manually.")

    def stop(self) -> bool:
        try:
            import pygame  # type: ignore

            if pygame.mixer.get_init():
                pygame.mixer.music.stop()
                return True
        except Exception:
            return False
        return False

    def is_playing(self) -> bool:
        try:
            import pygame  # type: ignore

            return bool(pygame.mixer.get_init() and pygame.mixer.music.get_busy())
        except Exception:
            return False
