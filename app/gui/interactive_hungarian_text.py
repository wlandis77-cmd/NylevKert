from __future__ import annotations

from collections.abc import Callable
import tkinter as tk

import customtkinter as ctk

from app.core.dictionary_models import DictionaryLookupResult
from app.core.dictionary_lookup import HungarianDictionaryLookupService
from app.core.hungarian_text_tokenizer import tokenize_hungarian_text
from app.gui import theme
from app.gui.background_tasks import run_background_task
from app.gui.dictionary_popup import DictionaryPopup


class InteractiveHungarianText(ctk.CTkFrame):
    def __init__(
        self,
        parent,
        text: str,
        dictionary_service: HungarianDictionaryLookupService | None = None,
        pronounce_callback: Callable[..., None] | None = None,
        add_to_srs_callback: Callable[[DictionaryLookupResult], str] | None = None,
        font_size: int = theme.FONT_BODY_LARGE,
        wrap_chars: int = 82,
        **kwargs,
    ) -> None:
        super().__init__(parent, fg_color="transparent", **kwargs)
        self.grid_columnconfigure(0, weight=1)
        self.dictionary_service = dictionary_service or HungarianDictionaryLookupService()
        self.pronounce_callback = pronounce_callback
        self.add_to_srs_callback = add_to_srs_callback
        self._popup: ctk.CTkToplevel | None = None
        self._lookup_request_id = 0
        self._tag_to_word: dict[str, str] = {}
        self._base_cursor = "arrow"
        height = _estimated_text_height(text, wrap_chars)

        self.text_widget = tk.Text(
            self,
            wrap="word",
            height=height,
            relief="flat",
            borderwidth=0,
            highlightthickness=0,
            bg=theme.CARD_BG,
            fg=theme.TEXT_PRIMARY,
            insertbackground=theme.TEXT_PRIMARY,
            selectbackground=theme.SOFT_BLUE,
            padx=0,
            pady=0,
            font=(theme.FONT_FAMILY, font_size),
            cursor=self._base_cursor,
        )
        self.text_widget.grid(row=0, column=0, sticky="ew")
        self._render_tokens(text)

    def _render_tokens(self, text: str) -> None:
        self.text_widget.configure(state="normal")
        self.text_widget.delete("1.0", "end")
        self.text_widget.tag_configure("word_base", foreground=theme.TEXT_PRIMARY)
        for index, token in enumerate(tokenize_hungarian_text(text)):
            start = self.text_widget.index("end-1c")
            self.text_widget.insert("end", token.text)
            end = self.text_widget.index("end-1c")
            if not token.is_word:
                continue
            tag = f"hu_word_{index}"
            self._tag_to_word[tag] = token.text
            self.text_widget.tag_add(tag, start, end)
            self.text_widget.tag_configure(tag, foreground=theme.TEXT_PRIMARY)
            self.text_widget.tag_bind(tag, "<Enter>", lambda _event, word_tag=tag: self._set_hover(word_tag, True))
            self.text_widget.tag_bind(tag, "<Leave>", lambda _event, word_tag=tag: self._set_hover(word_tag, False))
            self.text_widget.tag_bind(tag, "<Button-1>", lambda event, word_tag=tag: self._open_lookup(word_tag, event))
        self.text_widget.configure(state="disabled")

    def _set_hover(self, tag: str, active: bool) -> None:
        self.text_widget.configure(cursor="hand2" if active else self._base_cursor)
        self.text_widget.tag_configure(tag, background=theme.SOFT_MINT if active else theme.CARD_BG)

    def _open_lookup(self, tag: str, event: tk.Event) -> None:
        word = self._tag_to_word.get(tag, "")
        if not word:
            return
        if self._popup is not None and self._popup.winfo_exists():
            self._popup.destroy()
        self._lookup_request_id += 1
        request_id = self._lookup_request_id
        x = getattr(event, "x_root", None)
        y = getattr(event, "y_root", None)
        self._popup = self._lookup_loading_popup(word, x=x, y=y)

        def show_result(result: DictionaryLookupResult) -> None:
            if request_id != self._lookup_request_id or not self.winfo_exists():
                return
            if self._popup is not None and self._popup.winfo_exists():
                self._popup.destroy()
            self._popup = DictionaryPopup(
                self,
                result,
                pronounce_callback=self._pronounce,
                add_to_srs_callback=self.add_to_srs_callback,
                dictionary_missing=not self.dictionary_service.is_available(),
                x=x,
                y=y,
            )

        def show_error(_exc: BaseException) -> None:
            if request_id != self._lookup_request_id or not self.winfo_exists():
                return
            show_result(
                DictionaryLookupResult(
                    surface_form=word,
                    lemma="",
                    part_of_speech="",
                    short_definition="",
                    form_note="",
                    source="Kaikki Hungarian",
                    source_url=None,
                    confidence="none",
                )
            )

        run_background_task(
            self,
            "dictionary lookup",
            lambda: self.dictionary_service.lookup(word),
            show_result,
            on_error=show_error,
        )

    def _pronounce(self, word: str, on_status: Callable[[str], None] | None = None) -> None:
        if self.pronounce_callback is None:
            if on_status:
                on_status("Hungarian TTS is not available.")
            return
        try:
            self.pronounce_callback(word, on_status)
        except TypeError:
            self.pronounce_callback(word)

    def _lookup_loading_popup(self, word: str, *, x: int | None = None, y: int | None = None) -> ctk.CTkToplevel:
        popup = ctk.CTkToplevel(self)
        popup.title("Dictionary")
        popup.configure(fg_color=theme.CARD_BG)
        popup.resizable(False, False)
        popup.transient(self.winfo_toplevel())
        if x is not None and y is not None:
            popup.geometry(f"+{x}+{y}")
        popup.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            popup,
            text=word,
            text_color=theme.TEXT_PRIMARY,
            font=theme.font(theme.FONT_HEADING, "bold"),
            anchor="w",
        ).grid(row=0, column=0, sticky="ew", padx=theme.PAD_LG, pady=(theme.PAD_LG, theme.PAD_SM))
        ctk.CTkLabel(
            popup,
            text="Looking up dictionary entry...",
            text_color=theme.TEXT_SECONDARY,
            anchor="w",
        ).grid(row=1, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_LG))
        popup.bind("<Escape>", lambda _event: popup.destroy())
        popup.after(50, popup.lift)
        return popup


def _estimated_text_height(text: str, wrap_chars: int) -> int:
    lines = text.splitlines() or [text]
    estimated = 0
    for line in lines:
        estimated += max(1, (len(line) // max(20, wrap_chars)) + 1)
    return max(3, estimated)
