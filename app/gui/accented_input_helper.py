from __future__ import annotations

from typing import Any

import customtkinter as ctk

from app.gui import theme


LOWER_HUNGARIAN_ACCENT_CHARS = ["á", "é", "í", "ó", "ö", "ő", "ú", "ü", "ű"]
HUNGARIAN_ACCENT_CHARS = [
    *LOWER_HUNGARIAN_ACCENT_CHARS,
    *[char.upper() for char in LOWER_HUNGARIAN_ACCENT_CHARS],
]


def insert_accent_character(input_widget: Any, char: str) -> None:
    try:
        input_widget.insert("insert", char)
    except Exception:
        try:
            input_widget.insert("end", char)
        except Exception:
            return
    try:
        input_widget.focus_set()
    except Exception:
        pass


class AccentedInputHelper(ctk.CTkFrame):
    def __init__(self, master, input_widget: Any, **kwargs: Any) -> None:
        super().__init__(master, fg_color="transparent", **kwargs)
        self.input_widget = input_widget
        self.uppercase = False
        self.shift_button = ctk.CTkButton(
            self,
            text="Aa",
            width=38,
            height=28,
            corner_radius=theme.RADIUS_SM,
            fg_color=theme.SOFT_PURPLE,
            hover_color=theme.BORDER,
            text_color=theme.PRIMARY,
            font=theme.font(theme.FONT_SMALL, "bold"),
            command=self._toggle_case,
        )
        self.shift_button.grid(row=0, column=0, padx=(0, 4), pady=0)
        for index, char in enumerate(LOWER_HUNGARIAN_ACCENT_CHARS, start=1):
            ctk.CTkButton(
                self,
                text=char,
                width=34,
                height=28,
                corner_radius=theme.RADIUS_SM,
                fg_color=theme.SOFT_GRAY,
                hover_color=theme.BORDER,
                text_color=theme.TEXT_PRIMARY,
                font=theme.font(theme.FONT_SMALL, "bold"),
                command=lambda value=char: self.insert(value),
            ).grid(row=0, column=index, padx=2, pady=0)

    def insert(self, char: str) -> None:
        value = char.upper() if self.uppercase else char
        insert_accent_character(self.input_widget, value)

    def _toggle_case(self) -> None:
        self.uppercase = not self.uppercase
        self.shift_button.configure(
            fg_color=theme.PRIMARY if self.uppercase else theme.SOFT_PURPLE,
            text_color=theme.TEXT_ON_PRIMARY if self.uppercase else theme.PRIMARY,
        )
        try:
            self.input_widget.focus_set()
        except Exception:
            pass


def attach_accent_selector(
    parent,
    input_widget: Any,
    row: int,
    *,
    column: int = 0,
    padx: int | tuple[int, int] = 12,
    pady: tuple[int, int] = (4, 8),
    sticky: str = "w",
) -> AccentedInputHelper:
    helper = AccentedInputHelper(parent, input_widget)
    helper.grid(row=row, column=column, sticky=sticky, padx=padx, pady=pady)
    return helper
