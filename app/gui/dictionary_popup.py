from __future__ import annotations

from collections.abc import Callable
import tkinter as tk

import customtkinter as ctk

from app.core.dictionary_lookup import MISSING_DICTIONARY_MESSAGE
from app.core.dictionary_models import DictionaryLookupResult
from app.gui import theme
from app.gui.background_tasks import run_background_task
from app.gui.components import SecondaryButton


PronounceCallback = Callable[[str, Callable[[str], None] | None], None]
AddToSrsCallback = Callable[[DictionaryLookupResult], str]


class DictionaryPopup(ctk.CTkToplevel):
    def __init__(
        self,
        master,
        result: DictionaryLookupResult,
        pronounce_callback: PronounceCallback | None = None,
        add_to_srs_callback: AddToSrsCallback | None = None,
        dictionary_missing: bool = False,
        x: int | None = None,
        y: int | None = None,
    ) -> None:
        super().__init__(master)
        self.result = result
        self.pronounce_callback = pronounce_callback
        self.add_to_srs_callback = add_to_srs_callback
        self.status = ctk.StringVar(value="")
        self._click_away_root = master.winfo_toplevel()
        self._click_away_bind_id: str | None = None
        self._add_to_srs_button: ctk.CTkButton | None = None
        self.title("Dictionary")
        self.configure(fg_color=theme.CARD_BG)
        self.resizable(False, False)
        self.transient(master.winfo_toplevel())
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        if x is not None and y is not None:
            self.geometry(f"+{x}+{y}")

        self.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            self,
            text=result.surface_form or "Selected word",
            text_color=theme.TEXT_PRIMARY,
            font=theme.font(theme.FONT_HEADING, "bold"),
            anchor="w",
        ).grid(row=0, column=0, sticky="ew", padx=theme.PAD_LG, pady=(theme.PAD_LG, theme.PAD_SM))

        row = 1
        if dictionary_missing:
            row = self._message(row, MISSING_DICTIONARY_MESSAGE)
        elif result.confidence == "none":
            row = self._message(row, "No dictionary entry found.")
        else:
            row = self._entry_details(row)

        actions = ctk.CTkFrame(self, fg_color="transparent")
        actions.grid(
            row=row,
            column=0,
            sticky="ew",
            padx=theme.PAD_LG,
            pady=(theme.PAD_SM, theme.PAD_SM),
        )
        actions.grid_columnconfigure((0, 1), weight=1)
        SecondaryButton(actions, "Speaker", command=self._pronounce, width=120).grid(
            row=0,
            column=0,
            sticky="ew" if self._can_add_to_srs() else "w",
            padx=(0, theme.PAD_SM if self._can_add_to_srs() else 0),
        )
        if self._can_add_to_srs():
            self._add_to_srs_button = SecondaryButton(actions, "Add to SRS", command=self._add_to_srs, width=120)
            self._add_to_srs_button.grid(row=0, column=1, sticky="ew", padx=(theme.PAD_SM, 0))
        row += 1
        ctk.CTkLabel(
            self,
            textvariable=self.status,
            text_color=theme.TEXT_SECONDARY,
            font=theme.font(theme.FONT_SMALL),
            anchor="w",
            wraplength=300,
            justify="left",
        ).grid(row=row, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_LG))

        self.bind("<Escape>", lambda _event: self.destroy())
        self.after_idle(self._enable_click_away)
        self.after(50, self.lift)

    def destroy(self) -> None:
        self._disable_click_away()
        super().destroy()

    def _enable_click_away(self) -> None:
        if self._click_away_bind_id is not None:
            return
        try:
            if not self.winfo_exists():
                return
            self._click_away_bind_id = self._click_away_root.bind(
                "<ButtonPress-1>",
                self._close_from_click_away,
                add="+",
            )
        except tk.TclError:
            self._click_away_bind_id = None

    def _disable_click_away(self) -> None:
        if self._click_away_bind_id is None:
            return
        try:
            self._click_away_root.unbind("<ButtonPress-1>", self._click_away_bind_id)
        except tk.TclError:
            pass
        self._click_away_bind_id = None

    def _close_from_click_away(self, event: tk.Event) -> None:
        widget = getattr(event, "widget", None)
        if widget is not None and self._is_inside_popup(widget):
            return
        if self.winfo_exists():
            self.destroy()

    def _is_inside_popup(self, widget: tk.Misc) -> bool:
        while widget is not None:
            if widget == self:
                return True
            parent_name = widget.winfo_parent()
            if not parent_name:
                return False
            try:
                widget = widget._nametowidget(parent_name)
            except (KeyError, tk.TclError):
                return False
        return False

    def _message(self, row: int, message: str) -> int:
        ctk.CTkLabel(
            self,
            text=message,
            text_color=theme.TEXT_SECONDARY,
            anchor="w",
            wraplength=320,
            justify="left",
        ).grid(row=row, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))
        return row + 1

    def _entry_details(self, row: int) -> int:
        details = [
            ("lemma:", self.result.lemma),
            ("", self.result.part_of_speech),
            ("", self.result.short_definition),
        ]
        if self.result.form_note:
            details.append(("form:", self.result.form_note))
        for label, value in details:
            if not value:
                continue
            text = f"{label} {value}".strip()
            ctk.CTkLabel(
                self,
                text=text,
                text_color=theme.TEXT_SECONDARY if label else theme.TEXT_PRIMARY,
                anchor="w",
                wraplength=320,
                justify="left",
            ).grid(row=row, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, 4))
            row += 1
        return row

    def _pronounce(self) -> None:
        if self.pronounce_callback is None:
            self.status.set("Hungarian TTS is not available.")
            return
        self.pronounce_callback(self.result.surface_form, self.status.set)

    def _can_add_to_srs(self) -> bool:
        return (
            self.add_to_srs_callback is not None
            and self.result.confidence != "none"
            and bool((self.result.surface_form or self.result.lemma).strip())
            and bool(self.result.short_definition.strip())
        )

    def _add_to_srs(self) -> None:
        if self.add_to_srs_callback is None:
            self.status.set("Vocabulary SRS is not available.")
            return
        self.status.set("Adding to SRS...")

        def finish(message: str) -> None:
            if self._add_to_srs_button is not None:
                self._add_to_srs_button.configure(text="Added", state="disabled")
            self.status.set(message or "Added to Vocabulary SRS.")

        def fail(exc: BaseException) -> None:
            if isinstance(exc, ValueError):
                self.status.set(str(exc))
                return
            self.status.set("Could not add this word to SRS.")

        run_background_task(
            self,
            "dictionary SRS add",
            lambda: self.add_to_srs_callback(self.result),
            finish,
            on_error=fail,
            disabled_widgets=[self._add_to_srs_button],
        )
