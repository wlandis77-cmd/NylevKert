from __future__ import annotations

from pathlib import Path

import customtkinter as ctk

from app.core.models import Course, Unit
from app.core.spine import CourseSpine, CourseSpineLoader, UnitSpine
from app.gui import theme
from app.gui.components import AppCard, PillBadge, PrimaryButton, StatCard
from app.gui.widgets import ViewFrame, clear_frame


def level_accent(level: str) -> str:
    return {
        "A1": theme.SOFT_PURPLE,
        "A2": theme.SOFT_BLUE,
        "B1": theme.SOFT_MINT,
        "B2": theme.SOFT_PEACH,
    }.get(level, theme.SOFT_GRAY)


def playable_unit_lookup(course: Course) -> dict[int, Unit]:
    return {
        unit.unit_number or unit.number: unit
        for unit in course.units
        if unit.unit_number or unit.number
    }


class UnitDataLookupView(ViewFrame):
    def __init__(self, master, app, course: Course, root_dir: Path):
        super().__init__(master)
        self.app = app
        self.course = course
        self.root_dir = root_dir
        self.playable_units = playable_unit_lookup(course)
        self.selected_unit = ctk.StringVar(value="")
        self.lookup_values: list[str] = []
        self.lookup_by_label: dict[str, UnitSpine] = {}
        self.detail_frame: ctk.CTkFrame | None = None
        self.spine: CourseSpine | None = None
        self.render()

    def render(self) -> None:
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)
        scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        scroll.grid(row=0, column=0, sticky="nsew", padx=theme.PAD_LG, pady=theme.PAD_LG)
        scroll.grid_columnconfigure(0, weight=1)

        try:
            self.spine = CourseSpineLoader(self.root_dir / "curriculum" / "spines").load("hungarian")
        except Exception as exc:
            AppCard(scroll, title="Unit data unavailable", subtitle=str(exc), accent=theme.SOFT_PINK).grid(
                row=0, column=0, sticky="ew"
            )
            return

        self._build_lookup_values(self.spine)
        hero = AppCard(scroll, accent=theme.SOFT_BLUE)
        hero.grid(row=0, column=0, sticky="ew", pady=(0, theme.PAD_MD))
        hero.grid_columnconfigure(0, weight=1)
        hero.grid_columnconfigure(1, weight=0)
        ctk.CTkLabel(
            hero,
            text="Unit Data Lookup",
            text_color=theme.TEXT_PRIMARY,
            font=theme.font(30, "bold"),
            anchor="w",
        ).grid(row=0, column=0, sticky="ew", padx=theme.PAD_XL, pady=(theme.PAD_LG, 2))
        ctk.CTkLabel(
            hero,
            text="Search the planned Hungarian course spine and inspect playable unit metadata in one place.",
            text_color=theme.TEXT_SECONDARY,
            anchor="w",
            wraplength=840,
            justify="left",
        ).grid(row=1, column=0, sticky="ew", padx=theme.PAD_XL, pady=(0, theme.PAD_LG))
        selector = ctk.CTkComboBox(
            hero,
            values=self.lookup_values,
            variable=self.selected_unit,
            command=lambda _value: self._render_selected_unit(),
            width=360,
            state="readonly",
        )
        selector.grid(row=0, column=1, rowspan=2, sticky="e", padx=theme.PAD_XL, pady=theme.PAD_LG)

        summary = ctk.CTkFrame(scroll, fg_color="transparent")
        summary.grid(row=1, column=0, sticky="ew", pady=(0, theme.PAD_MD))
        summary.grid_columnconfigure((0, 1, 2, 3), weight=1, uniform="unit_data_stats")
        grammar_units = sum(1 for unit in self.spine.units if unit.unit_type == "grammar")
        mission_units = sum(1 for unit in self.spine.units if unit.unit_type == "mission")
        StatCard(summary, "Planned Units", str(len(self.spine.units)), theme.SOFT_PURPLE).grid(
            row=0, column=0, sticky="nsew", padx=(0, theme.PAD_SM)
        )
        StatCard(summary, "Playable Now", str(len(self.playable_units)), theme.SOFT_MINT).grid(
            row=0, column=1, sticky="nsew", padx=theme.PAD_SM
        )
        StatCard(summary, "Grammar Units", str(grammar_units), theme.SOFT_BLUE).grid(
            row=0, column=2, sticky="nsew", padx=theme.PAD_SM
        )
        StatCard(summary, "Mission Units", str(mission_units), theme.SOFT_PEACH).grid(
            row=0, column=3, sticky="nsew", padx=(theme.PAD_SM, 0)
        )

        self.detail_frame = ctk.CTkFrame(scroll, fg_color="transparent")
        self.detail_frame.grid(row=2, column=0, sticky="ew")
        self.detail_frame.grid_columnconfigure(0, weight=1)
        if self.lookup_values:
            self.selected_unit.set(self.lookup_values[0])
            self._render_selected_unit()

    def _build_lookup_values(self, spine: CourseSpine) -> None:
        values: list[str] = []
        lookup: dict[str, UnitSpine] = {}
        for unit in spine.units:
            label = f"Unit {unit.unit_number:03d} - {unit.title}"
            values.append(label)
            lookup[label] = unit
        self.lookup_values = values
        self.lookup_by_label = lookup

    def _render_selected_unit(self) -> None:
        if self.detail_frame is None:
            return
        clear_frame(self.detail_frame)
        unit = self.lookup_by_label.get(self.selected_unit.get())
        if unit is None:
            return
        playable = self.playable_units.get(unit.unit_number)
        card = AppCard(self.detail_frame)
        card.grid(row=0, column=0, sticky="ew")
        card.grid_columnconfigure(0, weight=1)
        card.grid_columnconfigure(1, weight=0)
        header = ctk.CTkFrame(card, fg_color="transparent")
        header.grid(row=0, column=0, columnspan=2, sticky="ew", padx=theme.PAD_LG, pady=(theme.PAD_LG, theme.PAD_SM))
        header.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            header,
            text=f"Unit {unit.unit_number}: {unit.title}",
            text_color=theme.TEXT_PRIMARY,
            font=theme.font(theme.FONT_HEADING, "bold"),
            anchor="w",
            wraplength=820,
            justify="left",
        ).grid(row=0, column=0, sticky="ew")
        badges = ctk.CTkFrame(header, fg_color="transparent")
        badges.grid(row=0, column=1, sticky="e", padx=(theme.PAD_MD, 0))
        PillBadge(badges, unit.cefr_level, "ready").grid(row=0, column=0, padx=(0, theme.PAD_SM))
        PillBadge(badges, unit.status.replace("_", " ").title(), unit.status).grid(row=0, column=1)

        meta = ctk.CTkFrame(card, fg_color="transparent")
        meta.grid(row=1, column=0, columnspan=2, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_MD))
        meta.grid_columnconfigure((0, 1, 2), weight=1, uniform="unit_meta")
        self._metric(meta, 0, "Type", unit.unit_type.title(), level_accent(unit.cefr_level))
        self._metric(meta, 1, "Target Lemmas", str(unit.target_lemma_count), theme.SOFT_MINT)
        self._metric(meta, 2, "Difficulty", f"{unit.estimated_difficulty}/10", theme.SOFT_PEACH)

        details = AppCard(card, title="Spine Metadata", accent=theme.CARD_BG)
        details.grid(row=2, column=0, sticky="nsew", padx=(theme.PAD_LG, theme.PAD_SM), pady=(0, theme.PAD_LG))
        details.grid_columnconfigure(0, weight=1)
        row = details._content_row
        for label, value in [
            ("Spine ID", unit.spine_id),
            ("Learner Role", unit.learner_role),
            ("Grammar Concepts", ", ".join(unit.grammar_concepts) or "None listed"),
            ("Grammar Outcome", unit.grammar_outcome),
            ("Vocabulary Frame", unit.functional_vocabulary_frame),
            ("Unit Test", f"{unit.unit_test_target_question_count} questions, pass at {unit.unit_test_passing_score:.0f}%"),
            ("Notes", unit.notes or "No notes."),
        ]:
            self._detail_row(details, row, label, value)
            row += 1

        side = AppCard(card, title="Playable Content", accent=theme.CARD_BG)
        side.grid(row=2, column=1, sticky="nsew", padx=(theme.PAD_SM, theme.PAD_LG), pady=(0, theme.PAD_LG))
        side.grid_columnconfigure(0, weight=1)
        next_row = self._render_completeness(side, unit, playable)
        if playable is not None:
            PrimaryButton(side, "Open in Learn", command=lambda: self.app.show_unit(playable.id)).grid(
                row=next_row,
                column=0,
                sticky="ew",
                padx=theme.PAD_LG,
                pady=(theme.PAD_MD, theme.PAD_LG),
            )

    def _metric(self, parent, column: int, label: str, value: str, accent: str) -> None:
        StatCard(parent, label, value, accent).grid(
            row=0,
            column=column,
            sticky="nsew",
            padx=(0 if column == 0 else theme.PAD_SM, 0 if column == 2 else theme.PAD_SM),
        )

    def _detail_row(self, parent, row: int, label: str, value: str) -> None:
        line = ctk.CTkFrame(parent, fg_color="transparent")
        line.grid(row=row, column=0, sticky="ew", padx=theme.PAD_LG, pady=theme.PAD_SM)
        line.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(
            line,
            text=label,
            text_color=theme.MUTED,
            font=theme.font(theme.FONT_SMALL, "bold"),
            anchor="w",
            width=132,
        ).grid(row=0, column=0, sticky="nw", padx=(0, theme.PAD_MD))
        ctk.CTkLabel(
            line,
            text=value,
            text_color=theme.TEXT_PRIMARY,
            anchor="w",
            wraplength=600,
            justify="left",
        ).grid(row=0, column=1, sticky="ew")

    def _render_completeness(self, parent, unit: UnitSpine, playable: Unit | None) -> int:
        row = parent._content_row
        content = unit.content_completeness
        items = [
            ("Vocabulary", content.vocabulary),
            ("Grammar", content.grammar),
            ("Reading", content.reading),
            ("Listening", content.listening),
            ("Writing", content.writing),
            ("Speaking", content.speaking),
            ("Quiz", content.quiz),
            ("Unit Test", content.unit_test),
        ]
        for index, (label, complete) in enumerate(items):
            line = ctk.CTkFrame(parent, fg_color="transparent")
            line.grid(row=row + index, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))
            line.grid_columnconfigure(0, weight=1)
            ctk.CTkLabel(line, text=label, text_color=theme.TEXT_PRIMARY, anchor="w").grid(row=0, column=0, sticky="ew")
            PillBadge(line, "Ready" if complete else "Planned", "complete" if complete else "planned").grid(
                row=0, column=1
            )
        if playable is None:
            note = "This unit is metadata only until imported or authored."
        else:
            vocab_count = sum(len(lesson.vocabulary) for lesson in playable.lessons)
            reading_count = sum(len(lesson.reading_items) for lesson in playable.lessons)
            listening_count = sum(len(lesson.listening_items) for lesson in playable.lessons)
            note = (
                f"Playable: {len(playable.lessons)} lessons, {vocab_count} vocabulary items, "
                f"{reading_count} readings, {listening_count} listening scripts, "
                f"{playable.unit_test.actual_questions_count} unit-test questions."
            )
        ctk.CTkLabel(
            parent,
            text=note,
            text_color=theme.TEXT_SECONDARY,
            wraplength=330,
            justify="left",
            anchor="w",
        ).grid(row=row + len(items), column=0, sticky="ew", padx=theme.PAD_LG, pady=(theme.PAD_SM, 0))
        return row + len(items) + 1
