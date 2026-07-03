from __future__ import annotations

import customtkinter as ctk
from tkinter import messagebox

from app.core.learning_path import get_next_recommended_unit, unit_is_openable
from app.core.models import Lesson, Unit
from app.core.progress_service import ProgressService
from app.gui import theme
from app.gui.background_tasks import run_background_task
from app.gui.components import AppCard, LockedButton, MiniProgressBar, PillBadge, PrimaryButton, SecondaryButton
from app.gui.widgets import ViewFrame


class UnitView(ViewFrame):
    def __init__(self, master, app, unit: Unit, progress: ProgressService):
        super().__init__(master)
        self.app = app
        self.unit = unit
        self.progress = progress
        self.render()

    def render(self) -> None:
        scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        scroll.grid(row=0, column=0, sticky="nsew", padx=theme.PAD_LG, pady=theme.PAD_LG)
        scroll.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        header = AppCard(scroll, accent=theme.SOFT_BLUE)
        header.grid(row=0, column=0, sticky="ew", pady=(0, theme.PAD_MD))
        header.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(header, text="Learn", text_color=theme.TEXT_SECONDARY, font=theme.font(theme.FONT_BODY, "bold"), anchor="w").grid(
            row=0, column=0, sticky="ew", padx=theme.PAD_XL, pady=(theme.PAD_LG, 0)
        )
        ctk.CTkLabel(header, text="Choose your next Hungarian study step", text_color=theme.TEXT_PRIMARY, font=theme.font(30, "bold"), anchor="w").grid(
            row=1, column=0, sticky="ew", padx=theme.PAD_XL, pady=(0, 2)
        )
        ctk.CTkLabel(
            header,
            text="Use the recommendation below, or jump to any available playable unit.",
            text_color=theme.TEXT_SECONDARY,
            anchor="w",
        ).grid(row=2, column=0, sticky="ew", padx=theme.PAD_XL, pady=(0, theme.PAD_LG))

        self._continue_learning_card(scroll).grid(row=1, column=0, sticky="ew", pady=(0, theme.PAD_MD))
        self._unit_selector(scroll).grid(row=2, column=0, sticky="ew", pady=(0, theme.PAD_MD))

        path = AppCard(
            scroll,
            title=f"Current Unit: Unit {self._unit_number(self.unit)}",
            subtitle="Lessons 1-7 are open study sections. Complete them in any order to unlock Lesson 8.",
        )
        path.grid(row=3, column=0, sticky="ew", pady=(0, theme.PAD_MD))
        path.grid_columnconfigure(0, weight=1)
        current_summary = ctk.CTkFrame(path, fg_color="transparent")
        current_summary.grid(row=2, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))
        current_summary.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            current_summary,
            text=f"{self.unit.title} - {self.unit.cefr_level or 'CEFR pending'}",
            text_color=theme.TEXT_PRIMARY,
            font=theme.font(theme.FONT_SUBHEADING, "bold"),
            anchor="w",
            wraplength=820,
            justify="left",
        ).grid(row=0, column=0, sticky="ew")
        current_percent = self._unit_percent(self.unit)
        MiniProgressBar(current_summary, current_percent / 100).grid(row=1, column=0, sticky="ew", pady=(theme.PAD_SM, 0))
        ctk.CTkLabel(
            current_summary,
            text=f"{current_percent:.0f}% complete",
            text_color=theme.TEXT_SECONDARY,
            font=theme.font(theme.FONT_SMALL, "bold"),
        ).grid(row=1, column=1, sticky="e", padx=(theme.PAD_SM, 0))
        for index, lesson in enumerate(self.unit.lessons):
            self._lesson_card(path, row=3 + index, index=index, lesson=lesson)
        next_row = 3 + len(self.unit.lessons)
        self._unit_test_card(path, row=next_row)

        details = AppCard(scroll, title="Unit Details")
        details.grid(row=4, column=0, sticky="ew", pady=(0, theme.PAD_LG))
        details.grid_columnconfigure((0, 1, 2), weight=1)
        self._detail(details, 2, 0, "Grammar", ", ".join(self.unit.grammar_concepts or self.unit.grammar_focus))
        self._detail(details, 2, 1, "Vocabulary", self.unit.vocabulary_frame or self.unit.vocabulary_theme)
        self._detail(details, 2, 2, "Target", f"{self.unit.target_lemma_count or 0} lemmas")
        export_button = SecondaryButton(
            details,
            "Add Lesson 2 vocab cards to SRS",
            command=lambda: self._add_completed_unit_cards_to_srs(export_button),
        )
        export_button.grid(
            row=3,
            column=0,
            columnspan=3,
            sticky="ew",
            padx=theme.PAD_LG,
            pady=(0, theme.PAD_LG),
        )

    def _continue_learning_card(self, parent) -> AppCard:
        card = AppCard(parent, title="Continue Learning", subtitle="Your next recommended unit based on local progress.")
        card.grid_columnconfigure(0, weight=1)
        unit = get_next_recommended_unit(self.app.course, self.progress)
        if not unit:
            ctk.CTkLabel(card, text="No playable units are loaded.", text_color=theme.TEXT_SECONDARY, anchor="w").grid(
                row=2, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_LG)
            )
            return card

        unlocked = unit_is_openable(self.app.course, self.progress, unit)
        completed = bool(self.progress.get_unit_progress(unit.id).get("completed"))
        started = self._unit_started(unit)
        percent = self._unit_percent(unit)
        status = "locked" if not unlocked else "complete" if completed else "in_progress" if started else "ready"

        ctk.CTkLabel(
            card,
            text=f"Unit {self._unit_number(unit)} - {unit.title}",
            text_color=theme.TEXT_PRIMARY,
            font=theme.font(theme.FONT_SUBHEADING, "bold"),
            anchor="w",
            wraplength=760,
            justify="left",
        ).grid(row=2, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, 2))
        ctk.CTkLabel(
            card,
            text=f"{unit.cefr_level or 'CEFR pending'} - {percent:.0f}% complete - {'Unlocked' if unlocked else 'Locked'}",
            text_color=theme.TEXT_SECONDARY,
            anchor="w",
        ).grid(row=3, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))
        MiniProgressBar(card, percent / 100).grid(row=4, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_LG))
        PillBadge(card, "Locked" if not unlocked else "Complete" if completed else "In Progress" if started else "Ready", status).grid(
            row=2, column=1, sticky="e", padx=theme.PAD_LG, pady=(0, theme.PAD_SM)
        )
        if not unlocked:
            LockedButton(card).grid(row=3, column=1, rowspan=2, sticky="e", padx=theme.PAD_LG, pady=(0, theme.PAD_LG))
        else:
            action_text = "Review Unit" if completed else "Continue Unit" if started else "Start Next Unit"
            PrimaryButton(card, action_text, command=lambda u=unit: self._open_recommended_unit(u), width=150).grid(
                row=3, column=1, rowspan=2, sticky="e", padx=theme.PAD_LG, pady=(0, theme.PAD_LG)
            )
        return card

    def _unit_selector(self, parent) -> AppCard:
        card = AppCard(parent, title="Select Unit", subtitle="Search, step through, or jump straight to any unit.")
        card.grid_columnconfigure(0, weight=1)
        units = list(self.app.course.units)
        message = ctk.StringVar(value="")
        if not units:
            ctk.CTkLabel(card, text="No playable units are loaded.", text_color=theme.TEXT_SECONDARY, anchor="w").grid(
                row=2, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_LG)
            )
            return card

        labels = [self._unit_selector_label(unit) for unit in units]
        label_to_unit = {label: unit for label, unit in zip(labels, units)}
        unit_ids = [unit.id for unit in units]
        selected = ctk.StringVar(value=self._unit_selector_label(self.unit))
        filter_var = ctk.StringVar(value="")

        # Search row: typing narrows the dropdown so the long unit list stays manageable.
        ctk.CTkLabel(
            card, text="Search units", text_color=theme.MUTED, font=theme.font(theme.FONT_SMALL, "bold"), anchor="w"
        ).grid(row=2, column=0, columnspan=2, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))
        filter_entry = ctk.CTkEntry(card, textvariable=filter_var, placeholder_text="Type a unit number or keyword")
        filter_entry.grid(row=3, column=0, columnspan=2, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))

        selector = ctk.CTkComboBox(card, values=labels, variable=selected, state="readonly")
        selector.grid(row=4, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))

        def open_label(label: str) -> None:
            unit = label_to_unit.get(label)
            if not unit:
                message.set("Select a unit first.")
                return
            if not unit_is_openable(self.app.course, self.progress, unit):
                message.set("This unit is locked. Pass the previous unit test to unlock it.")
                return
            self.app.show_unit(unit.id)

        SecondaryButton(card, "Open Selected Unit", command=lambda: open_label(selected.get()), width=170).grid(
            row=4, column=1, sticky="e", padx=(0, theme.PAD_LG), pady=(0, theme.PAD_SM)
        )

        def apply_filter(*_args) -> None:
            text = filter_var.get().strip().lower()
            matches = [label for label in labels if text in label.lower()] if text else labels
            if matches:
                selector.configure(values=matches)
                if selected.get() not in matches:
                    selected.set(matches[0])
                message.set("" if len(matches) == len(labels) else f"{len(matches)} unit(s) match.")
            else:
                selector.configure(values=labels)
                message.set("No units match that search.")

        filter_var.trace_add("write", apply_filter)

        stepper = ctk.CTkFrame(card, fg_color="transparent")
        stepper.grid(row=5, column=0, columnspan=2, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))
        stepper.grid_columnconfigure((0, 1), weight=1)

        def step(delta: int) -> None:
            current = unit_ids.index(self.unit.id) if self.unit.id in unit_ids else 0
            target = current + delta
            if not 0 <= target < len(units):
                message.set("You are at the end of the unit list.")
                return
            open_label(self._unit_selector_label(units[target]))

        SecondaryButton(stepper, "◀  Previous Unit", command=lambda: step(-1)).grid(
            row=0, column=0, sticky="ew", padx=(0, theme.PAD_SM)
        )
        SecondaryButton(stepper, "Next Unit  ▶", command=lambda: step(1)).grid(
            row=0, column=1, sticky="ew", padx=(theme.PAD_SM, 0)
        )

        ctk.CTkLabel(card, textvariable=message, text_color=theme.WARNING, anchor="w").grid(
            row=6, column=0, columnspan=2, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_LG)
        )
        return card

    def _lesson_card(self, parent, row: int, index: int, lesson: Lesson) -> None:
        progress = self.progress.get_lesson_progress(self.unit.id, lesson.id)
        unlocked = self.progress.lesson_unlocked(self.unit, lesson)
        complete = bool(progress.get("completed"))
        status = "complete" if complete else self.progress.unlocks.lesson_status(lesson, progress) if unlocked else "locked"
        percent = self.progress.unlocks.progress_percent(lesson, progress)

        if complete:
            circle_bg, circle_text, accent = theme.SOFT_MINT, "✓", theme.SOFT_MINT
        elif not unlocked:
            circle_bg, circle_text, accent = theme.SOFT_GRAY, str(lesson.lesson_number or index + 1), None
        else:
            circle_bg, circle_text, accent = theme.SOFT_PURPLE, str(lesson.lesson_number or index + 1), None

        card = AppCard(parent, accent=accent)
        card.grid(row=row, column=0, sticky="ew", padx=theme.PAD_LG, pady=theme.PAD_SM)
        card.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(
            card,
            text=circle_text,
            width=44,
            height=44,
            fg_color=circle_bg,
            corner_radius=22,
            text_color=theme.PRIMARY,
            font=theme.font(theme.FONT_SUBHEADING, "bold"),
        ).grid(row=0, column=0, rowspan=3, padx=theme.PAD_MD, pady=theme.PAD_MD)
        ctk.CTkLabel(
            card,
            text=f"Lesson {lesson.lesson_number}: {lesson.title}",
            text_color=theme.TEXT_PRIMARY,
            font=theme.font(theme.FONT_SUBHEADING, "bold"),
            anchor="w",
        ).grid(row=0, column=1, sticky="ew", pady=(theme.PAD_MD, 0))
        ctk.CTkLabel(card, text=self._lesson_summary(lesson), text_color=theme.TEXT_SECONDARY, anchor="w").grid(
            row=1, column=1, sticky="ew", pady=(0, theme.PAD_SM)
        )
        MiniProgressBar(card, percent / 100).grid(row=2, column=1, sticky="ew", pady=(0, theme.PAD_MD))
        PillBadge(card, "", status=status).grid(row=0, column=2, sticky="e", padx=theme.PAD_MD, pady=(theme.PAD_MD, 0))
        if not unlocked:
            LockedButton(card).grid(row=1, column=2, rowspan=2, sticky="e", padx=theme.PAD_MD)
        else:
            text = "Review" if complete else "Continue" if percent else "Start"
            SecondaryButton(card, text, command=lambda l=lesson: self.app.show_lesson(self.unit.id, l.id), width=110).grid(
                row=1, column=2, rowspan=2, sticky="e", padx=theme.PAD_MD
            )

    def _unit_test_card(self, parent, row: int) -> None:
        unlocked = self.progress.unit_test_unlocked(self.unit)
        card = AppCard(parent, accent=theme.SOFT_PEACH if unlocked else None)
        card.grid(row=row, column=0, sticky="ew", padx=theme.PAD_LG, pady=(theme.PAD_SM, theme.PAD_LG))
        card.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(
            card,
            text="8",
            width=44,
            height=44,
            fg_color=theme.SOFT_PEACH,
            corner_radius=22,
            text_color=theme.TEXT_PRIMARY,
            font=theme.font(theme.FONT_SUBHEADING, "bold"),
        ).grid(row=0, column=0, rowspan=2, padx=theme.PAD_MD, pady=theme.PAD_MD)
        ctk.CTkLabel(card, text="Lesson 8: Unit Test", text_color=theme.TEXT_PRIMARY, font=theme.font(theme.FONT_SUBHEADING, "bold"), anchor="w").grid(
            row=0, column=1, sticky="ew", pady=(theme.PAD_MD, 0)
        )
        message = "Ready for Unit Test." if unlocked else "Complete Lessons 1-7 to unlock the Unit Test."
        meta = (
            f"{message} Target: {self.unit.unit_test.target_question_count} questions, "
            f"difficulty {self.unit.unit_test.difficulty_target}/10, "
            f"{self.unit.unit_test.passing_score:.0f}% pass."
        )
        ctk.CTkLabel(card, text=meta, text_color=theme.TEXT_SECONDARY, anchor="w", wraplength=720, justify="left").grid(
            row=1, column=1, sticky="ew", pady=(0, theme.PAD_MD)
        )
        PillBadge(card, "Ready" if unlocked else "Locked", "ready" if unlocked else "locked").grid(
            row=0, column=2, sticky="e", padx=theme.PAD_MD, pady=(theme.PAD_MD, 0)
        )
        if unlocked:
            PrimaryButton(card, "Take Test", command=lambda: self.app.show_unit_test(self.unit.id), width=120).grid(
                row=1, column=2, sticky="e", padx=theme.PAD_MD, pady=(0, theme.PAD_MD)
            )
        else:
            LockedButton(card).grid(row=1, column=2, sticky="e", padx=theme.PAD_MD, pady=(0, theme.PAD_MD))

    def _detail(self, parent, row: int, column: int, label: str, value: str) -> None:
        frame = ctk.CTkFrame(parent, fg_color="transparent")
        frame.grid(row=row, column=column, sticky="nsew", padx=theme.PAD_LG, pady=(0, theme.PAD_LG))
        ctk.CTkLabel(frame, text=label, text_color=theme.MUTED, font=theme.font(theme.FONT_SMALL, "bold"), anchor="w").pack(anchor="w")
        ctk.CTkLabel(frame, text=value or "Placeholder", text_color=theme.TEXT_PRIMARY, anchor="w", wraplength=280, justify="left").pack(anchor="w")

    def _lesson_summary(self, lesson: Lesson) -> str:
        parts: list[str] = []
        if lesson.summary:
            parts.append(lesson.summary)
        if lesson.vocabulary:
            parts.append(f"{len(lesson.vocabulary)} words")
        if lesson.has_grammar_content():
            parts.append("grammar")
        if lesson.reading_items:
            parts.append("reading")
        if lesson.listening_items:
            parts.append("listening")
        if lesson.writing_prompts:
            parts.append("writing")
        if lesson.speaking_prompts:
            parts.append("speaking")
        if lesson.quiz:
            parts.append("mini quiz")
        return " - ".join(parts) if parts else "planned content"

    def _open_recommended_unit(self, unit: Unit) -> None:
        if not unit_is_openable(self.app.course, self.progress, unit):
            return
        if self.progress.get_unit_progress(unit.id).get("completed"):
            self.app.show_unit(unit.id)
            return
        if self._unit_started(unit):
            self._continue_unit(unit)
            return
        self.app.show_unit(unit.id)

    def _continue_unit(self, unit: Unit) -> None:
        for lesson in unit.lessons:
            if self.progress.lesson_unlocked(unit, lesson) and not self.progress.get_lesson_progress(unit.id, lesson.id).get("completed"):
                self.app.show_lesson(unit.id, lesson.id)
                return
        if self.progress.unit_test_unlocked(unit):
            self.app.show_unit_test(unit.id)

    def _unit_percent(self, unit: Unit) -> float:
        total_steps = len(unit.lessons) + 1
        if not total_steps:
            return 0.0
        completed = sum(1 for lesson in unit.lessons if self.progress.get_lesson_progress(unit.id, lesson.id).get("completed"))
        if self.progress.get_unit_progress(unit.id).get("completed"):
            completed += 1
        return completed / total_steps * 100

    def _unit_started(self, unit: Unit) -> bool:
        if self.progress.get_unit_progress(unit.id).get("best_score"):
            return True
        for lesson in unit.lessons:
            lesson_progress = self.progress.get_lesson_progress(unit.id, lesson.id)
            if any(
                lesson_progress.get(key)
                for key in (
                    "grammar_done",
                    "vocab_done",
                    "reading_score",
                    "listening_score",
                    "writing_score",
                    "speaking_score",
                    "quiz_score",
                    "completed",
                )
            ):
                return True
        return False

    def _unit_selector_label(self, unit: Unit) -> str:
        locked = "" if unit_is_openable(self.app.course, self.progress, unit) else " (Locked)"
        return f"Unit {self._unit_number(unit)} - {unit.title}{locked}"

    def _unit_number(self, unit: Unit) -> int:
        return unit.unit_number or unit.number

    def _add_completed_unit_cards_to_srs(self, button=None) -> None:
        if not self.progress.unit_vocab_ready_for_srs(self.unit.id):
            messagebox.showinfo("SRS", "Complete Lesson 2 vocabulary study before adding these cards to SRS.")
            return
        run_background_task(
            self,
            "unit vocabulary SRS export",
            lambda: self.progress.export_unit_to_srs(self.unit.id),
            lambda result: messagebox.showinfo("SRS", result.message or f"Added {result.cards_created} new review cards."),
            on_error=lambda exc: messagebox.showerror("SRS", f"Could not add cards to SRS:\n{exc}"),
            disabled_widgets=[button],
        )
