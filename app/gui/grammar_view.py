from __future__ import annotations

import customtkinter as ctk

from app.core.models import Course
from app.core.progress_service import ProgressService
from app.gui import theme
from app.gui.components import AppCard, PillBadge, SecondaryButton
from app.gui.widgets import ViewFrame


class GrammarLibraryView(ViewFrame):
    def __init__(self, master, app, course: Course, progress: ProgressService):
        super().__init__(master)
        self.app = app
        self.course = course
        self.progress = progress
        self.render()

    def render(self) -> None:
        scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        scroll.grid(row=0, column=0, sticky="nsew", padx=theme.PAD_LG, pady=theme.PAD_LG)
        scroll.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)
        ctk.CTkLabel(
            scroll,
            text="Grammar",
            text_color=theme.TEXT_PRIMARY,
            font=theme.font(30, "bold"),
            anchor="w",
        ).grid(row=0, column=0, sticky="ew", pady=(0, theme.PAD_MD))

        row = 1
        for unit in self.course.units:
            for lesson in unit.lessons:
                card = AppCard(scroll)
                card.grid(row=row, column=0, sticky="ew", pady=theme.PAD_SM)
                card.grid_columnconfigure(0, weight=1)
                ctk.CTkLabel(
                    card,
                    text=lesson.title,
                    text_color=theme.TEXT_PRIMARY,
                    font=theme.font(theme.FONT_HEADING, "bold"),
                    anchor="w",
                ).grid(row=0, column=0, sticky="ew", padx=theme.PAD_LG, pady=(theme.PAD_LG, 2))
                PillBadge(card, "Open", "ready").grid(
                    row=0, column=1, sticky="e", padx=theme.PAD_LG, pady=(theme.PAD_LG, 0)
                )
                ctk.CTkLabel(
                    card,
                    text=lesson.grammar_explanation,
                    wraplength=880,
                    justify="left",
                    text_color=theme.TEXT_SECONDARY,
                    anchor="w",
                ).grid(row=1, column=0, columnspan=2, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_MD))
                examples = " - ".join(f"{example.hungarian} = {example.english}" for example in lesson.grammar_examples[:2])
                ctk.CTkLabel(card, text=examples, text_color=theme.MUTED, anchor="w", wraplength=860).grid(
                    row=2, column=0, columnspan=2, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_MD)
                )
                SecondaryButton(card, "Practice", command=lambda u=unit, l=lesson: self.app.show_lesson(u.id, l.id)).grid(
                    row=3, column=0, columnspan=2, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_LG)
                )
                row += 1
