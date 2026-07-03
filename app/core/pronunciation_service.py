from __future__ import annotations

import hashlib
from collections.abc import Callable


PronunciationStatusCallback = Callable[[str], None]


class PronunciationService:
    def __init__(self, play_text_callback: Callable[..., None] | None = None) -> None:
        self.play_text_callback = play_text_callback

    def pronounce_hungarian(
        self,
        text: str,
        on_status: PronunciationStatusCallback | None = None,
    ) -> None:
        word = str(text or "").strip()
        if not word:
            if on_status:
                on_status("No word selected.")
            return
        if self.play_text_callback is None:
            if on_status:
                on_status("Hungarian TTS is not available.")
            return
        cache_key = f"dictionary_{hashlib.sha256(word.encode('utf-8')).hexdigest()[:16]}"
        try:
            self.play_text_callback(word, cache_key=cache_key, on_status=on_status)
        except TypeError:
            self.play_text_callback(word, cache_key)
            if on_status:
                on_status("Playing pronunciation...")
