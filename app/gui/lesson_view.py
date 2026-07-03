from __future__ import annotations

import logging
import re
import threading
import time
from typing import Any
from tkinter import messagebox

import customtkinter as ctk

from app.ai.grading import WritingGrader
from app.ai.provider_base import WritingGradeRequest
from app.core.diagnostics import log_exception
from app.core.dictionary_models import DictionaryLookupResult
from app.core.lesson_results import build_quiz_result_summary, format_quiz_result_summary
from app.core.models import Lesson, Question, Unit
from app.core.progress_service import ProgressService
from app.core.scoring import ScoringService
from app.core.text_normalization import missing_or_changed_words, similarity_score, word_diff
from app.core.transcription_context_builder import build_transcription_context
from app.core.vocab_study import UnitVocabStudyService
from app.gui import theme
from app.gui.accented_input_helper import attach_accent_selector
from app.gui.background_tasks import run_background_task
from app.gui.components import EmptyStateCard, MiniProgressBar, PillBadge, PrimaryButton, SecondaryButton
from app.gui.interactive_hungarian_text import InteractiveHungarianText
from app.gui.widgets import ViewFrame, make_card, swap_children


LISTENING_SPEED_OPTIONS = {"0.50x": 0.5, "0.75x": 0.75, "1.00x": 1.0}
PERF_LOGGER = logging.getLogger("nyelvkert.performance")


def available_lesson_tabs(lesson: Lesson) -> list[str]:
    tabs: list[str] = []
    if lesson.vocabulary:
        tabs.append("Vocab")
    if lesson.has_grammar_content():
        tabs.append("Grammar")
    if lesson.listening_items:
        tabs.append("Listen")
    if lesson.reading_items:
        tabs.append("Read")
    if lesson.writing_prompts:
        tabs.append("Write")
    if lesson.speaking_prompts:
        tabs.append("Speak")
    if lesson.quiz:
        tabs.append("Quiz")
    return tabs


class LessonView(ViewFrame):
    def __init__(
        self,
        master,
        app,
        unit: Unit,
        lesson: Lesson,
        progress: ProgressService,
        scoring: ScoringService,
        grader: WritingGrader,
    ):
        super().__init__(master)
        self.app = app
        self.unit = unit
        self.lesson = lesson
        self.progress = progress
        self.scoring = scoring
        self.grader = grader
        self.vocab_study = UnitVocabStudyService(progress.db, app.course)
        self.dictionary_service = getattr(app, "dictionary_lookup", None)
        self._show_vocab_list = False
        self._vocab_batch_size = 5
        self._vocab_phase = ""
        self._vocab_index = 0
        self._vocab_review_queue: list[dict[str, Any]] = []
        self._vocab_choice_queue: list[dict[str, Any]] = []
        self._vocab_written_queue: list[dict[str, Any]] = []
        self._vocab_written_ready_queue: list[dict[str, Any]] = []
        self._vocab_current_writing_retries: list[dict[str, Any]] = []
        self._vocab_choice_retry_queue: list[dict[str, Any]] = []
        self._vocab_writing_retry_queue: list[dict[str, Any]] = []
        self._vocab_audio_status = ctk.StringVar(value="")
        self.render()

    def render(self) -> None:
        self.grid_rowconfigure(1, weight=1)
        self._render_header()
        tab_names = available_lesson_tabs(self.lesson)
        if not tab_names:
            frame = self._scroll(self)
            frame.grid(row=1, column=0, sticky="nsew", padx=theme.PAD_LG, pady=(0, theme.PAD_LG))
            self._empty_state(frame, "No activities have been added for this lesson yet.")
            return

        renderers = {
            "Vocab": self._render_vocabulary,
            "Grammar": self._render_grammar,
            "Listen": self._render_listening,
            "Read": self._render_reading,
            "Write": self._render_writing,
            "Speak": self._render_speaking,
            "Quiz": self._render_quiz,
        }

        if len(tab_names) == 1:
            frame = self._scroll(self)
            frame.grid(row=1, column=0, sticky="nsew", padx=theme.PAD_LG, pady=(0, theme.PAD_LG))
            renderers[tab_names[0]](frame)
            return

        tabs = ctk.CTkTabview(
            self,
            corner_radius=theme.RADIUS_LG,
            fg_color=theme.CARD_BG,
            segmented_button_selected_color=theme.PRIMARY,
            segmented_button_selected_hover_color=theme.PRIMARY_HOVER,
            segmented_button_unselected_color=theme.SOFT_PURPLE,
            segmented_button_unselected_hover_color=theme.BORDER,
            text_color=theme.TEXT_PRIMARY,
        )
        tabs.grid(row=1, column=0, sticky="nsew", padx=theme.PAD_LG, pady=(0, theme.PAD_LG))
        for tab_name in tab_names:
            tabs.add(tab_name)
            renderers[tab_name](self._scroll(tabs.tab(tab_name)))

    def _render_header(self) -> None:
        header = ctk.CTkFrame(
            self,
            fg_color=theme.CARD_BG,
            border_color=theme.BORDER,
            border_width=1,
            corner_radius=theme.RADIUS_LG,
        )
        header.grid(row=0, column=0, sticky="ew", padx=theme.PAD_LG, pady=(theme.PAD_LG, theme.PAD_MD))
        header.grid_columnconfigure(1, weight=1)
        SecondaryButton(header, "Back", width=88, command=lambda: self.app.show_unit(self.unit.id)).grid(
            row=0, column=0, rowspan=2, sticky="w", padx=theme.PAD_LG, pady=theme.PAD_LG
        )
        title = f"Lesson {self.lesson.lesson_number}: {self.lesson.title}"
        ctk.CTkLabel(
            header,
            text=title,
            text_color=theme.TEXT_PRIMARY,
            font=theme.font(theme.FONT_TITLE, "bold"),
            anchor="w",
        ).grid(row=0, column=1, sticky="ew", padx=(0, theme.PAD_MD), pady=(theme.PAD_LG, 2))
        subtitle = self.lesson.summary or self.unit.outcome or self.unit.title_en or self.unit.title
        ctk.CTkLabel(
            header,
            text=f"Unit {self.unit.unit_number or self.unit.number}: {self.unit.title_en or self.unit.title}  |  {subtitle}",
            text_color=theme.TEXT_SECONDARY,
            font=theme.font(theme.FONT_BODY),
            anchor="w",
            wraplength=820,
            justify="left",
        ).grid(row=1, column=1, sticky="ew", padx=(0, theme.PAD_MD), pady=(0, theme.PAD_LG))
        progress = self.progress.get_lesson_progress(self.unit.id, self.lesson.id)
        completed = bool(progress.get("completed"))
        PillBadge(header, "Complete" if completed else "Ready", "complete" if completed else "ready").grid(
            row=0, column=2, rowspan=2, sticky="e", padx=theme.PAD_LG, pady=theme.PAD_LG
        )

    def _scroll(self, parent):
        frame = ctk.CTkScrollableFrame(parent, fg_color="transparent")
        if parent is not self:
            frame.pack(fill="both", expand=True)
        frame.grid_columnconfigure(0, weight=1)
        return frame

    def _empty_state(self, parent, message: str, row: int = 0) -> None:
        EmptyStateCard(parent, "Coming later", message).grid(row=row, column=0, sticky="ew", padx=0, pady=theme.PAD_MD)

    def _saved_answer(self, activity_type: str, prompt_id: str) -> str | None:
        return self.progress.get_activity_draft(self.unit.id, self.lesson.id, activity_type, prompt_id)

    def _save_answer_draft(self, activity_type: str, prompt_id: str, user_answer: str) -> None:
        self.progress.save_activity_draft(self.unit.id, self.lesson.id, activity_type, prompt_id, user_answer)

    def _bind_var_draft(self, var: ctk.StringVar, activity_type: str, prompt_id: str) -> None:
        var.trace_add("write", lambda *_: self._save_answer_draft(activity_type, prompt_id, var.get()))

    def _bind_text_draft(self, textbox: ctk.CTkTextbox, activity_type: str, prompt_id: str) -> None:
        def persist(_event=None) -> None:
            self._save_answer_draft(activity_type, prompt_id, textbox.get("1.0", "end").strip())

        textbox.bind("<KeyRelease>", persist, add="+")
        textbox.bind("<FocusOut>", persist, add="+")

    def _section_title(self, parent, row: int, title: str, subtitle: str = "") -> int:
        ctk.CTkLabel(
            parent,
            text=title,
            text_color=theme.TEXT_PRIMARY,
            font=theme.font(theme.FONT_HEADING, "bold"),
            anchor="w",
        ).grid(row=row, column=0, sticky="ew", padx=2, pady=(theme.PAD_SM, 2))
        row += 1
        if subtitle:
            ctk.CTkLabel(
                parent,
                text=subtitle,
                text_color=theme.TEXT_SECONDARY,
                font=theme.font(theme.FONT_BODY),
                anchor="w",
                wraplength=840,
                justify="left",
            ).grid(row=row, column=0, sticky="ew", padx=2, pady=(0, theme.PAD_MD))
            row += 1
        return row

    def _render_grammar(self, parent) -> None:
        row = self._section_title(
            parent,
            0,
            "Grammar Lesson",
            "Read the explanation, notice the recognition targets, then try the quick check.",
        )
        explanation = self.lesson.grammar_explanation.strip()
        if explanation:
            card = make_card(parent, row, padx=0, pady=theme.PAD_SM)
            ctk.CTkLabel(
                card,
                text="Core explanation",
                text_color=theme.TEXT_PRIMARY,
                font=theme.font(theme.FONT_SUBHEADING, "bold"),
                anchor="w",
            ).grid(row=0, column=0, sticky="ew", padx=theme.PAD_LG, pady=(theme.PAD_LG, theme.PAD_SM))
            paragraph_row = 1
            for paragraph in self._paragraphs(explanation):
                ctk.CTkLabel(
                    card,
                    text=paragraph,
                    text_color=theme.TEXT_PRIMARY,
                    font=theme.font(theme.FONT_BODY_LARGE),
                    anchor="w",
                    wraplength=860,
                    justify="left",
                ).grid(row=paragraph_row, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_MD))
                paragraph_row += 1
            row += 1
        else:
            unique_blocks = self._unique_grammar_blocks()
            for block in unique_blocks:
                card = make_card(parent, row, padx=0, pady=theme.PAD_SM)
                ctk.CTkLabel(
                    card,
                    text=str(block.get("title", "Grammar note")),
                    font=theme.font(theme.FONT_SUBHEADING, "bold"),
                    anchor="w",
                ).grid(row=0, column=0, sticky="ew", padx=theme.PAD_LG, pady=(theme.PAD_LG, theme.PAD_SM))
                for idx, paragraph in enumerate(self._paragraphs(str(block.get("body", ""))), start=1):
                    ctk.CTkLabel(
                        card,
                        text=paragraph,
                        text_color=theme.TEXT_PRIMARY,
                        font=theme.font(theme.FONT_BODY_LARGE),
                        anchor="w",
                        wraplength=860,
                        justify="left",
                    ).grid(row=idx, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_MD))
                row += 1

        row = self._render_key_targets(parent, row)
        row = self._render_grammar_examples(parent, row)
        self._render_grammar_practice(parent, row)

    def _paragraphs(self, text: str) -> list[str]:
        paragraphs = [line.strip() for line in re.split(r"\n\s*\n|\n", text) if line.strip()]
        return paragraphs or [text.strip()]

    def _unique_grammar_blocks(self) -> list[dict[str, Any]]:
        explanation = re.sub(r"\s+", " ", self.lesson.grammar_explanation).strip()
        blocks: list[dict[str, Any]] = []
        for block in self.lesson.grammar_blocks:
            body = re.sub(r"\s+", " ", str(block.get("body", ""))).strip()
            if explanation and body == explanation:
                continue
            blocks.append(block)
        return blocks

    def _render_key_targets(self, parent, row: int) -> int:
        if self.unit.unit_number == 1 or self.unit.number == 1:
            title = "Key recognition targets"
            targets = ["cs", "dz", "dzs", "gy", "ly", "ny", "sz", "ty", "zs"]
            vowels = ["\u00e1", "\u00e9", "\u00ed", "\u00f3", "\u00f6", "\u0151", "\u00fa", "\u00fc", "\u0171"]
            groups = [("Multi-character letters", targets), ("Accented vowels", vowels)]
        elif self.unit.unit_number == 2 or self.unit.number == 2:
            title = "Key sound-length targets"
            groups = [
                ("Vowel pairs", ["a/\u00e1", "e/\u00e9", "i/\u00ed", "o/\u00f3", "\u00f6/\u0151", "u/\u00fa", "\u00fc/\u0171"]),
                ("Long digraph spellings", ["ssz", "nny", "ggy"]),
            ]
        else:
            return row

        card = make_card(parent, row, padx=0, pady=theme.PAD_SM)
        ctk.CTkLabel(
            card,
            text=title,
            text_color=theme.TEXT_PRIMARY,
            font=theme.font(theme.FONT_SUBHEADING, "bold"),
            anchor="w",
        ).grid(row=0, column=0, sticky="ew", padx=theme.PAD_LG, pady=(theme.PAD_LG, theme.PAD_SM))
        group_row = 1
        for label, targets in groups:
            ctk.CTkLabel(card, text=label, text_color=theme.TEXT_SECONDARY, anchor="w").grid(
                row=group_row, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM)
            )
            group_row += 1
            chips = ctk.CTkFrame(card, fg_color="transparent")
            chips.grid(row=group_row, column=0, sticky="w", padx=theme.PAD_LG, pady=(0, theme.PAD_MD))
            for index, target in enumerate(targets):
                PillBadge(chips, target, "ready").grid(row=0, column=index, padx=(0, theme.PAD_SM), pady=(0, theme.PAD_SM))
            group_row += 1
        return row + 1

    def _render_grammar_examples(self, parent, row: int) -> int:
        if not self.lesson.grammar_examples and not self.lesson.grammar_notes:
            return row
        card = make_card(parent, row, padx=0, pady=theme.PAD_SM)
        card_row = 0
        ctk.CTkLabel(card, text="Examples and notes", font=theme.font(theme.FONT_SUBHEADING, "bold"), anchor="w").grid(
            row=card_row, column=0, sticky="ew", padx=theme.PAD_LG, pady=(theme.PAD_LG, theme.PAD_SM)
        )
        card_row += 1
        for example in self.lesson.grammar_examples:
            text = f"{example.hungarian} - {example.english}"
            if example.note:
                text += f"\n{example.note}"
            ctk.CTkLabel(card, text=text, text_color=theme.TEXT_PRIMARY, wraplength=840, justify="left", anchor="w").grid(
                row=card_row, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_MD)
            )
            card_row += 1
        for note in self.lesson.grammar_notes:
            ctk.CTkLabel(card, text=note, text_color=theme.TEXT_SECONDARY, wraplength=840, justify="left", anchor="w").grid(
                row=card_row, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_MD)
            )
            card_row += 1
        return row + 1

    def _render_grammar_practice(self, parent, row: int) -> None:
        if not self.lesson.mini_check:
            SecondaryButton(
                parent,
                "Mark Grammar Read",
                command=lambda: self.progress.mark_section_done(self.unit.id, self.lesson.id, "grammar_done"),
            ).grid(row=row, column=0, sticky="ew", padx=0, pady=theme.PAD_MD)
            return

        question = self.lesson.mini_check
        card = make_card(parent, row, padx=0, pady=theme.PAD_SM)
        ctk.CTkLabel(card, text="Quick check", font=theme.font(theme.FONT_SUBHEADING, "bold"), anchor="w").grid(
            row=0, column=0, sticky="ew", padx=theme.PAD_LG, pady=(theme.PAD_LG, theme.PAD_SM)
        )
        ctk.CTkLabel(card, text=question.prompt, font=theme.font(theme.FONT_BODY_LARGE), anchor="w", wraplength=840, justify="left").grid(
            row=1, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM)
        )
        saved_answer = self._saved_answer("grammar", question.id)
        if question.choices:
            initial_answer = saved_answer if saved_answer in ["Select", *question.choices] else "Select"
        else:
            initial_answer = saved_answer if saved_answer is not None else ""
        answer_var = ctk.StringVar(value=initial_answer)
        self._bind_var_draft(answer_var, "grammar", question.id)
        if question.choices:
            ctk.CTkOptionMenu(card, values=["Select", *question.choices], variable=answer_var).grid(
                row=2, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM)
            )
        else:
            answer_entry = ctk.CTkEntry(card, textvariable=answer_var)
            answer_entry.grid(row=2, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))
            attach_accent_selector(card, answer_entry, 3, padx=theme.PAD_LG)
        result = ctk.CTkLabel(card, text="", anchor="w", wraplength=840, justify="left")
        result.grid(row=5, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_LG))

        def check() -> None:
            self._save_answer_draft("grammar", question.id, answer_var.get())
            report = self.scoring.score_question(question, answer_var.get())
            if report.correct:
                self.progress.mark_section_done(self.unit.id, self.lesson.id, "grammar_done")
                result.configure(text="Correct. Grammar marked complete.", text_color=theme.SUCCESS)
            else:
                result.configure(text=f"Try again. {report.feedback}", text_color=theme.DANGER)

        PrimaryButton(card, "Check", command=check).grid(row=4, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))

    def _render_vocabulary(self, parent) -> None:
        if not self.lesson.vocabulary:
            self._empty_state(parent, "No vocabulary items have been added for this lesson yet.")
            return
        self.vocab_study.initialize_unit_vocab_study(self.unit.id)
        self._render_vocab_study(parent)

    def _render_vocab_study(
        self,
        parent,
        *,
        mode: str = "",
        message: str = "",
    ) -> None:
        swap_children(parent, lambda: self._build_vocab_study(parent, mode=mode, message=message))

    def _build_vocab_study(
        self,
        parent,
        *,
        mode: str = "",
        message: str = "",
    ) -> None:
        counts = self.vocab_study.get_unit_vocab_counts(self.unit.id)
        percent = self.vocab_study.get_unit_vocab_completion_percent(self.unit.id)
        row = self._section_title(
            parent,
            0,
            "Unit Vocabulary Study",
            "Use English prompts to recall the Hungarian forms, then reinforce them with choice and typing practice.",
        )
        progress_card = make_card(parent, row, padx=0, pady=theme.PAD_SM)
        progress_card.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            progress_card,
            text=f"{counts['completed']} complete / {counts['total']} total",
            text_color=theme.TEXT_PRIMARY,
            font=theme.font(theme.FONT_SUBHEADING, "bold"),
            anchor="w",
        ).grid(row=0, column=0, sticky="ew", padx=theme.PAD_LG, pady=(theme.PAD_LG, theme.PAD_SM))
        MiniProgressBar(progress_card, percent / 100).grid(row=1, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_LG))
        row += 1
        if message:
            ctk.CTkLabel(
                parent,
                text=message,
                text_color=theme.TEXT_SECONDARY,
                font=theme.font(theme.FONT_BODY),
                anchor="w",
                wraplength=840,
                justify="left",
            ).grid(row=row, column=0, sticky="ew", padx=2, pady=(0, theme.PAD_SM))
            row += 1

        if not self._vocab_phase:
            self._start_vocab_batch()

        current = self._current_vocab_card()
        if self._vocab_phase == "complete":
            self.progress.mark_section_done(self.unit.id, self.lesson.id, "vocab_done")
            complete_card = make_card(parent, row, padx=0, pady=theme.PAD_SM)
            ctk.CTkLabel(
                complete_card,
                text="Vocabulary complete for this unit.",
                text_color=theme.TEXT_PRIMARY,
                font=theme.font(theme.FONT_SUBHEADING, "bold"),
                anchor="w",
            ).grid(row=0, column=0, sticky="ew", padx=theme.PAD_LG, pady=(theme.PAD_LG, theme.PAD_SM))
            ctk.CTkLabel(
                complete_card,
                text="These cards can still be reviewed later through the global Review area.",
                text_color=theme.TEXT_SECONDARY,
                wraplength=840,
                justify="left",
                anchor="w",
            ).grid(row=1, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_LG))
            row += 1
        elif current is None:
            self._finish_vocab_batch(parent)
            return
        elif self._vocab_phase == "review" and mode == "answer":
            row = self._render_vocab_answer(parent, row, current)
        elif self._vocab_phase == "review":
            row = self._render_vocab_front(parent, row, current)
        elif self._vocab_phase == "choice":
            row = self._render_vocab_choice(parent, row, current)
        else:
            row = self._render_vocab_written(parent, row, current)

        controls = ctk.CTkFrame(parent, fg_color="transparent")
        controls.grid(row=row, column=0, sticky="ew", padx=0, pady=theme.PAD_SM)
        controls.grid_columnconfigure((0, 1), weight=1)
        SecondaryButton(
            controls,
            "Hide List" if self._show_vocab_list else "Show List",
            command=lambda: self._toggle_vocab_list(parent),
        ).grid(row=0, column=0, sticky="ew", padx=(0, theme.PAD_SM))
        SecondaryButton(controls, "Reset Unit Vocab Study", command=lambda: self._confirm_vocab_reset(parent)).grid(
            row=0, column=1, sticky="ew", padx=(theme.PAD_SM, 0)
        )
        row += 1
        if self._show_vocab_list:
            self._render_vocab_list(parent, row)

    def _start_vocab_batch(self) -> None:
        choice_retries = self._dedupe_vocab_cards(self._vocab_choice_retry_queue)
        writing_retries = self._dedupe_vocab_cards(self._vocab_writing_retry_queue)
        self._vocab_choice_retry_queue = []
        self._vocab_writing_retry_queue = []
        retry_ids = self._vocab_ids([*choice_retries, *writing_retries])
        fresh_cards = self.vocab_study.get_next_vocab_cards(
            self.unit.id,
            self._vocab_batch_size,
            step="unreviewed",
            exclude_vocab_item_ids=retry_ids,
        )
        if not fresh_cards and not choice_retries and not writing_retries:
            choice_retries = self.vocab_study.get_next_vocab_cards(self.unit.id, self._vocab_batch_size, step="choice")
            choice_ids = self._vocab_ids(choice_retries)
            writing_retries = self.vocab_study.get_next_vocab_cards(
                self.unit.id,
                self._vocab_batch_size,
                step="writing",
                exclude_vocab_item_ids=choice_ids,
            )
        self._vocab_review_queue = fresh_cards
        self._vocab_choice_queue = [*fresh_cards, *choice_retries]
        self._vocab_current_writing_retries = writing_retries
        self._vocab_written_ready_queue = []
        self._vocab_written_queue = writing_retries if not self._vocab_choice_queue else []
        self._vocab_index = 0
        if self._vocab_review_queue:
            self._vocab_phase = "review"
        elif self._vocab_choice_queue:
            self._vocab_phase = "choice"
        elif self._vocab_written_queue:
            self._vocab_phase = "written"
        else:
            self._vocab_phase = "complete"

    def _current_vocab_card(self) -> dict[str, Any] | None:
        queue = {
            "review": self._vocab_review_queue,
            "choice": self._vocab_choice_queue,
            "written": self._vocab_written_queue,
        }.get(self._vocab_phase, [])
        if 0 <= self._vocab_index < len(queue):
            return queue[self._vocab_index]
        return None

    def _current_vocab_count_label(self) -> str:
        queue = {
            "review": self._vocab_review_queue,
            "choice": self._vocab_choice_queue,
            "written": self._vocab_written_queue,
        }.get(self._vocab_phase, [])
        if not queue:
            return ""
        labels = {"review": "Review", "choice": "Meaning", "written": "Writing"}
        return f"{labels.get(self._vocab_phase, 'Card')} {self._vocab_index + 1} of {len(queue)}"

    def _complete_vocab_review_card(self, parent) -> None:
        current = self._current_vocab_card()
        if not current:
            self._render_vocab_study(parent)
            return
        self.vocab_study.mark_flashcard_reviewed(int(current["vocab_item_id"]))
        self._vocab_index += 1
        if self._vocab_index < len(self._vocab_review_queue):
            self._render_vocab_study(parent, message="Card reviewed. Keep going through this five-word set.")
            return
        self._vocab_phase = "choice"
        self._vocab_index = 0
        if self._vocab_choice_queue:
            self._render_vocab_study(parent, message="Review set complete. Now choose the Hungarian forms.")
        else:
            self._begin_vocab_written_phase(parent)

    def _advance_vocab_choice(self, parent, card_data: dict[str, Any], correct: bool) -> None:
        if correct:
            self._vocab_written_ready_queue.append(card_data)
            next_message = "Correct."
        else:
            self._vocab_choice_retry_queue.append(card_data)
            next_message = "Not quite. It will come back after the next five-card set."
        self._vocab_index += 1
        if self._vocab_index < len(self._vocab_choice_queue):
            self._render_vocab_study(parent, message=next_message)
            return
        self._begin_vocab_written_phase(parent, "Multiple choice finished. Now type the Hungarian forms.")

    def _begin_vocab_written_phase(self, parent, message: str = "") -> None:
        self._vocab_written_queue = [
            *self._dedupe_vocab_cards(self._vocab_written_ready_queue),
            *self._dedupe_vocab_cards(self._vocab_current_writing_retries),
        ]
        self._vocab_written_ready_queue = []
        self._vocab_current_writing_retries = []
        self._vocab_phase = "written"
        self._vocab_index = 0
        if self._vocab_written_queue:
            self._render_vocab_study(parent, message=message)
        else:
            self._finish_vocab_batch(parent, "Batch finished. Starting the next five-card set.")

    def _advance_vocab_written(self, parent, card_data: dict[str, Any], correct: bool) -> None:
        next_message = "Correct. That card is complete for unit study."
        if not correct:
            self._vocab_writing_retry_queue.append(card_data)
            next_message = "Not quite. It will come back after the next five-card set."
        self._vocab_index += 1
        if self._vocab_index < len(self._vocab_written_queue):
            self._render_vocab_study(parent, message=next_message)
            return
        self._finish_vocab_batch(parent, "Batch finished. Starting the next five-card set.")

    def _finish_vocab_batch(self, parent, message: str = "") -> None:
        if self.vocab_study.is_unit_vocab_complete(self.unit.id):
            self.progress.mark_section_done(self.unit.id, self.lesson.id, "vocab_done")
            self._clear_vocab_batch_state(include_retries=True)
            self._vocab_phase = "complete"
            self._render_vocab_study(parent)
            return
        self._clear_vocab_batch_state()
        self._render_vocab_study(parent, message=message)

    def _clear_vocab_batch_state(self, *, include_retries: bool = False) -> None:
        self._vocab_phase = ""
        self._vocab_index = 0
        self._vocab_review_queue = []
        self._vocab_choice_queue = []
        self._vocab_written_queue = []
        self._vocab_written_ready_queue = []
        self._vocab_current_writing_retries = []
        if include_retries:
            self._vocab_choice_retry_queue = []
            self._vocab_writing_retry_queue = []

    def _dedupe_vocab_cards(self, cards: list[dict[str, Any]]) -> list[dict[str, Any]]:
        deduped: list[dict[str, Any]] = []
        seen: set[int] = set()
        for card in cards:
            vocab_item_id = int(card["vocab_item_id"])
            if vocab_item_id in seen:
                continue
            seen.add(vocab_item_id)
            deduped.append(card)
        return deduped

    def _vocab_ids(self, cards: list[dict[str, Any]]) -> set[int]:
        return {int(card["vocab_item_id"]) for card in cards}

    def _render_vocab_front(self, parent, row: int, card_data: dict[str, Any]) -> int:
        self._vocab_audio_status.set("")
        card = make_card(parent, row, padx=0, pady=theme.PAD_SM)
        card.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            card,
            text=self._current_vocab_count_label() or "Flashcard",
            text_color=theme.MUTED,
            font=theme.font(theme.FONT_SMALL, "bold"),
            anchor="w",
        ).grid(
            row=0, column=0, sticky="ew", padx=theme.PAD_LG, pady=(theme.PAD_LG, 0)
        )
        ctk.CTkLabel(
            card,
            text=str(card_data["english"]),
            text_color=theme.TEXT_PRIMARY,
            font=theme.font(34, "bold"),
            anchor="w",
            wraplength=820,
            justify="left",
        ).grid(row=1, column=0, sticky="ew", padx=theme.PAD_LG, pady=(2, theme.PAD_SM))
        details = "  |  ".join(part for part in [str(card_data.get("part_of_speech") or ""), str(card_data.get("functional_role") or "")] if part)
        ctk.CTkLabel(card, text=details, text_color=theme.TEXT_SECONDARY, font=theme.font(theme.FONT_BODY), anchor="w", wraplength=820).grid(
            row=2, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_MD)
        )
        buttons = ctk.CTkFrame(card, fg_color="transparent")
        buttons.grid(row=3, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_LG))
        buttons.grid_columnconfigure(0, weight=1)
        PrimaryButton(
            buttons,
            "Reveal Hungarian",
            command=lambda: self._reveal_vocab_answer(parent, card_data),
        ).grid(row=0, column=0, sticky="ew")
        return row + 1

    def _reveal_vocab_answer(self, parent, card_data: dict[str, Any]) -> None:
        self._vocab_audio_status.set("")
        self._render_vocab_study(parent, mode="answer")
        self._play_vocab_card_audio(card_data)

    def _play_vocab_card_audio(self, card_data: dict[str, Any]) -> None:
        self.app.play_text_async(
            str(card_data["hungarian"]),
            f"unit_vocab_{card_data.get('vocab_item_id', '')}",
            on_status=self._vocab_audio_status.set,
        )

    def _render_vocab_answer(self, parent, row: int, card_data: dict[str, Any]) -> int:
        card = make_card(parent, row, padx=0, pady=theme.PAD_SM)
        card.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            card,
            text=self._current_vocab_count_label(),
            text_color=theme.MUTED,
            font=theme.font(theme.FONT_SMALL, "bold"),
            anchor="w",
        ).grid(row=0, column=0, sticky="ew", padx=theme.PAD_LG, pady=(theme.PAD_LG, 0))
        ctk.CTkLabel(
            card,
            text=str(card_data["english"]),
            text_color=theme.TEXT_SECONDARY,
            font=theme.font(theme.FONT_BODY_LARGE),
            anchor="w",
            wraplength=820,
            justify="left",
        ).grid(row=1, column=0, sticky="ew", padx=theme.PAD_LG, pady=(2, theme.PAD_SM))
        ctk.CTkLabel(
            card,
            text=str(card_data["hungarian"]),
            text_color=theme.TEXT_PRIMARY,
            font=theme.font(34, "bold"),
            anchor="w",
            wraplength=820,
            justify="left",
        ).grid(row=2, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))
        role = str(card_data.get("functional_role") or "")
        if role:
            ctk.CTkLabel(card, text=role, text_color=theme.TEXT_SECONDARY, wraplength=820, justify="left", anchor="w").grid(
                row=3, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_MD)
            )
        actions = ctk.CTkFrame(card, fg_color="transparent")
        actions.grid(row=4, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))
        actions.grid_columnconfigure((0, 1), weight=1)
        SecondaryButton(
            actions,
            "Audio",
            command=lambda: self._play_vocab_card_audio(card_data),
        ).grid(row=0, column=0, sticky="ew", padx=(0, theme.PAD_SM))
        PrimaryButton(
            actions,
            "Continue",
            command=lambda: self._complete_vocab_review_card(parent),
        ).grid(row=0, column=1, sticky="ew", padx=(theme.PAD_SM, 0))
        ctk.CTkLabel(card, textvariable=self._vocab_audio_status, text_color=theme.TEXT_SECONDARY, anchor="w").grid(
            row=5, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_LG)
        )
        return row + 1

    def _render_vocab_choice(self, parent, row: int, card_data: dict[str, Any]) -> int:
        card = make_card(parent, row, padx=0, pady=theme.PAD_SM)
        ctk.CTkLabel(
            card,
            text=self._current_vocab_count_label() or "Choose the Hungarian",
            text_color=theme.MUTED,
            font=theme.font(theme.FONT_SMALL, "bold"),
            anchor="w",
        ).grid(row=0, column=0, sticky="ew", padx=theme.PAD_LG, pady=(theme.PAD_LG, 0))
        ctk.CTkLabel(card, text="Choose the Hungarian", font=theme.font(theme.FONT_SUBHEADING, "bold"), anchor="w").grid(
            row=1, column=0, sticky="ew", padx=theme.PAD_LG, pady=(2, theme.PAD_SM)
        )
        ctk.CTkLabel(card, text=str(card_data["english"]), font=theme.font(28, "bold"), anchor="w", wraplength=820, justify="left").grid(
            row=2, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_MD)
        )
        selected = ctk.StringVar(value="")
        options = self.vocab_study.multiple_choice_options(self.unit.id, int(card_data["vocab_item_id"]))
        for index, option in enumerate(options):
            ctk.CTkRadioButton(
                card,
                text=option,
                variable=selected,
                value=option,
                text_color=theme.TEXT_PRIMARY,
                font=theme.font(theme.FONT_BODY_LARGE),
            ).grid(row=3 + index, column=0, sticky="w", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))
        feedback = ctk.CTkLabel(card, text="", anchor="w", wraplength=820, justify="left")
        feedback.grid(row=7, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))

        def submit() -> None:
            if not selected.get():
                feedback.configure(text="Choose an answer first.", text_color=theme.WARNING)
                return
            correct = self.vocab_study.grade_vocab_multiple_choice(int(card_data["vocab_item_id"]), selected.get())
            self._advance_vocab_choice(parent, card_data, correct)

        PrimaryButton(card, "Check Hungarian", command=submit).grid(row=8, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_LG))
        return row + 1

    def _render_vocab_written(self, parent, row: int, card_data: dict[str, Any]) -> int:
        card = make_card(parent, row, padx=0, pady=theme.PAD_SM)
        ctk.CTkLabel(
            card,
            text=self._current_vocab_count_label() or "Written recall",
            text_color=theme.MUTED,
            font=theme.font(theme.FONT_SMALL, "bold"),
            anchor="w",
        ).grid(row=0, column=0, sticky="ew", padx=theme.PAD_LG, pady=(theme.PAD_LG, 0))
        ctk.CTkLabel(card, text="Written recall", font=theme.font(theme.FONT_SUBHEADING, "bold"), anchor="w").grid(
            row=1, column=0, sticky="ew", padx=theme.PAD_LG, pady=(2, theme.PAD_SM)
        )
        ctk.CTkLabel(
            card,
            text=f"Type the Hungarian for: {card_data['english']}",
            text_color=theme.TEXT_PRIMARY,
            font=theme.font(theme.FONT_BODY_LARGE),
            anchor="w",
            wraplength=820,
            justify="left",
        ).grid(row=2, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))
        answer = ctk.StringVar(value="")
        entry = ctk.CTkEntry(card, textvariable=answer, font=theme.font(theme.FONT_BODY_LARGE))
        entry.grid(row=3, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))
        attach_accent_selector(card, entry, 4, padx=theme.PAD_LG)
        feedback = ctk.CTkLabel(card, text="", anchor="w", wraplength=820, justify="left")
        feedback.grid(row=6, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))

        def submit() -> None:
            if not answer.get().strip():
                feedback.configure(text="Type an answer first.", text_color=theme.WARNING)
                return
            correct = self.vocab_study.grade_vocab_written_recall(int(card_data["vocab_item_id"]), answer.get())
            self._advance_vocab_written(parent, card_data, correct)

        PrimaryButton(card, "Check Recall", command=submit).grid(row=5, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_LG))
        return row + 1

    def _toggle_vocab_list(self, parent) -> None:
        self._show_vocab_list = not self._show_vocab_list
        self._render_vocab_study(parent)

    def _confirm_vocab_reset(self, parent) -> None:
        if messagebox.askyesno("Reset vocabulary study", "Reset unit vocabulary study progress for this unit?"):
            self._clear_vocab_batch_state(include_retries=True)
            self.vocab_study.reset_unit_vocab_study(self.unit.id)
            self.progress.db.execute(
                """
                UPDATE lessons_progress
                SET vocab_done = 0, completed = 0
                WHERE course_id = ? AND unit_id = ? AND lesson_id = ?
                """,
                (self.app.course.course_id, self.unit.id, self.lesson.id),
            )
            self._render_vocab_study(parent, message="Unit vocabulary study was reset.")

    def _render_vocab_list(self, parent, row: int) -> None:
        card = make_card(parent, row, padx=0, pady=theme.PAD_SM)
        ctk.CTkLabel(card, text="Browse all words", font=theme.font(theme.FONT_SUBHEADING, "bold"), anchor="w").grid(
            row=0, column=0, sticky="ew", padx=theme.PAD_LG, pady=(theme.PAD_LG, theme.PAD_SM)
        )
        for index, item in enumerate(self.lesson.vocabulary, start=1):
            text = f"{item.hungarian} - {item.english}"
            if item.part_of_speech:
                text += f"  |  {item.part_of_speech}"
            ctk.CTkLabel(card, text=text, text_color=theme.TEXT_PRIMARY, font=theme.font(theme.FONT_BODY), anchor="w", wraplength=840).grid(
                row=index, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM)
            )

    def _render_reading(self, parent) -> None:
        if not self.lesson.reading_items:
            self._empty_state(parent, "No reading item has been added for this lesson yet.")
            return
        row = self._section_title(parent, 0, "Reading Practice", "Read the short controlled passages and answer the checks.")
        for item in self.lesson.reading_items:
            card = make_card(parent, row, padx=0, pady=theme.PAD_SM)
            ctk.CTkLabel(card, text=item.title, font=theme.font(theme.FONT_SUBHEADING, "bold"), anchor="w").grid(
                row=0, column=0, sticky="ew", padx=theme.PAD_LG, pady=(theme.PAD_LG, theme.PAD_SM)
            )
            InteractiveHungarianText(
                card,
                text=item.passage,
                dictionary_service=self.dictionary_service,
                pronounce_callback=self._pronounce_dictionary_word,
                add_to_srs_callback=self._add_dictionary_word_to_srs,
            ).grid(row=1, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_LG))
            row += 1
            row = self._render_question_activity(parent, item.questions, row, "reading", item.id)

    def _render_listening(self, parent) -> None:
        if not self.lesson.listening_items:
            self._empty_state(parent, "No listening item has been added for this lesson yet.")
            return
        row = self._section_title(parent, 0, "Listening Practice", "Play the TTS-ready script, then answer the check.")
        for item in self.lesson.listening_items:
            card = make_card(parent, row, padx=0, pady=theme.PAD_SM)
            card.grid_columnconfigure(0, weight=1)
            ctk.CTkLabel(card, text=item.title, font=theme.font(theme.FONT_SUBHEADING, "bold"), anchor="w").grid(
                row=0, column=0, sticky="ew", padx=theme.PAD_LG, pady=(theme.PAD_LG, theme.PAD_SM)
            )
            ctk.CTkLabel(
                card,
                text="Audio is generated at the selected speed the first time and reused after that.",
                text_color=theme.TEXT_SECONDARY,
                anchor="w",
                wraplength=820,
                justify="left",
            ).grid(row=1, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))
            status = ctk.StringVar(value="")
            button_holder: dict[str, ctk.CTkButton] = {}
            audio_speed = ctk.StringVar(value="1.00x")
            audio_buttons = ctk.CTkFrame(card, fg_color="transparent")
            audio_buttons.grid(row=2, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))
            audio_buttons.grid_columnconfigure(1, weight=1)

            ctk.CTkLabel(
                audio_buttons,
                text="Speed",
                text_color=theme.TEXT_SECONDARY,
                font=theme.font(theme.FONT_SMALL, "bold"),
                anchor="w",
            ).grid(row=0, column=0, sticky="w", padx=(0, theme.PAD_SM), pady=(0, theme.PAD_SM))
            speed_control = ctk.CTkSegmentedButton(
                audio_buttons,
                values=list(LISTENING_SPEED_OPTIONS.keys()),
                variable=audio_speed,
                height=34,
                fg_color=theme.SOFT_GRAY,
                selected_color=theme.PRIMARY,
                selected_hover_color=theme.PRIMARY_HOVER,
                unselected_color=theme.SOFT_PURPLE,
                unselected_hover_color=theme.BORDER,
                text_color=theme.TEXT_PRIMARY,
            )
            speed_control.grid(row=0, column=1, sticky="ew", pady=(0, theme.PAD_SM))
            speed_control.set("1.00x")

            play_stop_buttons = ctk.CTkFrame(audio_buttons, fg_color="transparent")
            play_stop_buttons.grid(row=1, column=0, columnspan=2, sticky="ew")
            play_stop_buttons.grid_columnconfigure((0, 1), weight=1)

            def play(text=item.text, item_id=item.id, status=status, holder=button_holder, speed_var=audio_speed) -> None:
                play_button = holder.get("play")
                stop_button = holder.get("stop")
                if play_button:
                    play_button.configure(state="disabled")
                if stop_button:
                    stop_button.configure(state="normal")

                def done() -> None:
                    if play_button:
                        play_button.configure(state="normal")
                    if stop_button:
                        stop_button.configure(state="disabled")

                self.app.play_text_async(
                    text,
                    item_id,
                    speed=LISTENING_SPEED_OPTIONS.get(speed_var.get(), 1.0),
                    on_status=status.set,
                    on_done=done,
                )

            def stop(status=status, holder=button_holder) -> None:
                self.app.stop_audio(on_status=status.set)
                play_button = holder.get("play")
                stop_button = holder.get("stop")
                if play_button:
                    play_button.configure(state="normal")
                if stop_button:
                    stop_button.configure(state="disabled")

            play_button = SecondaryButton(play_stop_buttons, "Play Audio", command=play)
            stop_button = SecondaryButton(play_stop_buttons, "Stop Audio", command=stop, state="disabled")
            button_holder["play"] = play_button
            button_holder["stop"] = stop_button
            play_button.grid(row=0, column=0, sticky="ew", padx=(0, theme.PAD_SM))
            stop_button.grid(row=0, column=1, sticky="ew", padx=(theme.PAD_SM, 0))
            ctk.CTkLabel(card, textvariable=status, text_color=theme.TEXT_SECONDARY, anchor="w").grid(
                row=3, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM)
            )

            script_frame = ctk.CTkFrame(card, fg_color="transparent")
            script_frame.grid(row=4, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_LG))
            script_frame.grid_columnconfigure(0, weight=1)

            def reveal_script(text=item.text, frame=script_frame) -> None:
                def build() -> None:
                    InteractiveHungarianText(
                        frame,
                        text=text,
                        dictionary_service=self.dictionary_service,
                        pronounce_callback=self._pronounce_dictionary_word,
                        add_to_srs_callback=self._add_dictionary_word_to_srs,
                    ).grid(row=0, column=0, sticky="ew")

                swap_children(frame, build)

            SecondaryButton(script_frame, "Reveal Script", command=reveal_script, width=150).grid(row=0, column=0, sticky="w")
            row += 1
            row = self._render_question_activity(parent, item.questions, row, "listening", item.id)

    def _pronounce_dictionary_word(self, word: str, on_status=None) -> None:
        pronunciation = getattr(self.app, "pronunciation", None)
        if pronunciation is not None:
            pronunciation.pronounce_hungarian(word, on_status)
            return
        if hasattr(self.app, "play_text_async"):
            self.app.play_text_async(word, f"dictionary_{word}", on_status=on_status)
            return
        if on_status:
            on_status("Hungarian TTS is not available.")

    def _add_dictionary_word_to_srs(self, result: DictionaryLookupResult) -> str:
        add_to_srs = getattr(self.app, "add_dictionary_lookup_to_srs", None)
        if add_to_srs is None:
            return "Vocabulary SRS is not available."
        return add_to_srs(result)

    def _render_question_activity(
        self,
        parent,
        questions: list[Question],
        start_row: int,
        activity_type: str,
        prompt_id: str,
    ) -> int:
        answer_vars: dict[str, ctk.StringVar] = {}
        row = start_row
        if not questions:
            self._empty_state(parent, f"No {activity_type} questions have been added yet.", row)
            return row + 1
        for question in questions:
            card = make_card(parent, row, padx=0, pady=theme.PAD_SM)
            ctk.CTkLabel(
                card,
                text=question.prompt,
                text_color=theme.TEXT_PRIMARY,
                font=theme.font(theme.FONT_BODY_LARGE),
                anchor="w",
                wraplength=840,
                justify="left",
            ).grid(row=0, column=0, sticky="ew", padx=theme.PAD_LG, pady=(theme.PAD_LG, theme.PAD_SM))
            if question.choices or question.type == "true_false":
                values = question.choices if question.choices else ["true", "false"]
                saved_answer = self._saved_answer(activity_type, question.id)
                initial_answer = saved_answer if saved_answer in ["Select", *values] else "Select"
                var = ctk.StringVar(value=initial_answer)
                answer_vars[question.id] = var
                self._bind_var_draft(var, activity_type, question.id)
                ctk.CTkOptionMenu(card, values=["Select", *values], variable=var).grid(
                    row=1, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_LG)
                )
            else:
                saved_answer = self._saved_answer(activity_type, question.id)
                var = ctk.StringVar(value=saved_answer if saved_answer is not None else "")
                answer_vars[question.id] = var
                self._bind_var_draft(var, activity_type, question.id)
                entry = ctk.CTkEntry(card, textvariable=var)
                entry.grid(row=1, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))
                attach_accent_selector(card, entry, 2, padx=theme.PAD_LG, pady=(0, theme.PAD_LG))
            row += 1

        result_box = ctk.CTkTextbox(parent, height=190, wrap="word", font=theme.font(theme.FONT_BODY))
        result_box.grid(row=row + 1, column=0, sticky="ew", padx=0, pady=(0, theme.PAD_MD))
        result_box.insert("1.0", "Results will appear here after you submit.")
        result_box.configure(state="disabled")

        def grade() -> None:
            answers = {qid: var.get() for qid, var in answer_vars.items()}
            report = self.scoring.score_questions(questions, answers)
            for detail in report.results:
                self._save_answer_draft(activity_type, detail.question_id, detail.user_answer)
                self.progress.record_attempt(
                    self.unit.id,
                    self.lesson.id,
                    activity_type,
                    detail.question_id,
                    detail.user_answer,
                    detail.expected,
                    detail.score / detail.max_score * 100 if detail.max_score else 0,
                    {"correct": detail.correct, "feedback": detail.feedback},
                    passed=detail.correct,
                )
            self.progress.save_lesson_score(self.unit.id, self.lesson.id, activity_type, report.score)
            summary = build_quiz_result_summary(questions, answers, report)
            result_box.configure(state="normal")
            result_box.delete("1.0", "end")
            result_box.insert("1.0", format_quiz_result_summary(summary))
            result_box.configure(state="disabled")

        SecondaryButton(parent, "Submit Answers", command=grade).grid(row=row, column=0, sticky="ew", padx=0, pady=theme.PAD_MD)
        return row + 2

    def _render_writing(self, parent) -> None:
        if not self.lesson.writing_prompts:
            self._empty_state(parent, "No writing prompt has been added for this lesson yet.")
            return
        has_ai_rubric = any(self._is_ai_rubric_prompt(prompt) for prompt in self.lesson.writing_prompts)
        subtitle = (
            "Write your answer in Hungarian. Open-ended prompts are graded against the lesson rubric."
            if has_ai_rubric
            else "Write your answer first. Accepted examples appear only after grading."
        )
        row = self._section_title(parent, 0, "Writing Practice", subtitle)
        for prompt in self.lesson.writing_prompts:
            is_ai_rubric = self._is_ai_rubric_prompt(prompt)
            card = make_card(parent, row, padx=0, pady=theme.PAD_SM)
            card.grid_columnconfigure(0, weight=1)
            ctk.CTkLabel(
                card,
                text=prompt.prompt,
                text_color=theme.TEXT_PRIMARY,
                font=theme.font(theme.FONT_BODY_LARGE),
                anchor="w",
                wraplength=860,
                justify="left",
            ).grid(row=0, column=0, sticky="ew", padx=theme.PAD_LG, pady=(theme.PAD_LG, theme.PAD_SM))
            answer_row = 1
            if is_ai_rubric:
                if prompt.student_instruction:
                    ctk.CTkLabel(
                        card,
                        text=prompt.student_instruction,
                        text_color=theme.TEXT_SECONDARY,
                        anchor="w",
                        wraplength=840,
                        justify="left",
                    ).grid(row=answer_row, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))
                    answer_row += 1
                details: list[str] = []
                if prompt.target_length:
                    details.append(f"Target length: {prompt.target_length}")
                if prompt.required_grammar:
                    details.append(f"Required grammar: {', '.join(prompt.required_grammar)}")
                if prompt.required_vocabulary:
                    details.append(f"Required vocabulary: {', '.join(prompt.required_vocabulary)}")
                if details:
                    ctk.CTkLabel(
                        card,
                        text="\n".join(details),
                        text_color=theme.MUTED,
                        anchor="w",
                        wraplength=840,
                        justify="left",
                    ).grid(row=answer_row, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))
                    answer_row += 1
            answer = ctk.CTkTextbox(card, height=148 if is_ai_rubric else 96, wrap="word", font=theme.font(theme.FONT_BODY_LARGE))
            answer.grid(row=answer_row, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))
            saved_answer = self._saved_answer("writing", prompt.id)
            if saved_answer:
                answer.insert("1.0", saved_answer)
            self._bind_text_draft(answer, "writing", prompt.id)
            attach_accent_selector(card, answer, answer_row + 1, padx=theme.PAD_LG)
            feedback = ctk.CTkTextbox(card, height=138, wrap="word", font=theme.font(theme.FONT_BODY))
            feedback.grid(row=answer_row + 4, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_LG))
            feedback.insert("1.0", "Feedback will appear here after you submit.")
            feedback.configure(state="disabled")

            def grade(
                prompt=prompt,
                answer=answer,
                feedback=feedback,
                is_ai_rubric=is_ai_rubric,
                button_getter=lambda: grade_button,
            ) -> None:
                user_answer = answer.get("1.0", "end").strip()
                self._save_answer_draft("writing", prompt.id, user_answer)
                if not user_answer:
                    feedback.configure(state="normal")
                    feedback.delete("1.0", "end")
                    feedback.insert("1.0", "Write an answer first.")
                    feedback.configure(state="disabled")
                    return
                request = WritingGradeRequest(
                    target_language=self.app.course.language,
                    user_answer=user_answer,
                    prompt=prompt.prompt,
                    expected_grammar_focus=prompt.expected_grammar_focus,
                    expected_vocabulary=prompt.expected_vocabulary,
                    accepted_answers=prompt.accepted_answers,
                    cefr_level=prompt.cefr_level,
                    unit_number=self.unit.unit_number or self.unit.number,
                    unit_title=self.unit.title,
                    lesson_number=self.lesson.lesson_number,
                    lesson_title=self.lesson.title,
                    vocabulary_focus=prompt.vocabulary_focus or prompt.expected_vocabulary,
                    rubric_notes=prompt.rubric_notes,
                    grading_mode=prompt.grading_mode,
                    prompt_type=prompt.prompt_type,
                    target_length=prompt.target_length,
                    required_grammar=prompt.required_grammar,
                    required_vocabulary=prompt.required_vocabulary,
                    ai_grading_rubric=prompt.ai_grading_rubric,
                    grammar_feedback_guidance=prompt.grammar_feedback_guidance,
                    spelling_feedback_guidance=prompt.spelling_feedback_guidance,
                    student_instruction=prompt.student_instruction,
                    challenge_option=prompt.challenge_option,
                )
                feedback.configure(state="normal")
                feedback.delete("1.0", "end")
                feedback.insert("1.0", "Grading writing answer...")
                feedback.configure(state="disabled")

                def finish(grade_result) -> None:
                    self.progress.save_lesson_score(self.unit.id, self.lesson.id, "writing", grade_result.score)
                    expected = "AI rubric" if self._is_ai_rubric_prompt(prompt) else prompt.accepted_answers[0] if prompt.accepted_answers else ""
                    self.progress.record_attempt(
                        self.unit.id,
                        self.lesson.id,
                        "writing",
                        prompt.id,
                        user_answer,
                        expected,
                        grade_result.score,
                        grade_result.to_dict(),
                        passed=grade_result.is_pass,
                    )
                    feedback.configure(state="normal")
                    feedback.delete("1.0", "end")
                    feedback.insert("1.0", self._format_writing_result(grade_result, prompt, user_answer))
                    feedback.configure(state="disabled")

                def fail(exc: BaseException) -> None:
                    log_exception(self.app.root_dir / "diagnostics" / "last_ai_grading_error.log", exc)
                    feedback.configure(state="normal")
                    feedback.delete("1.0", "end")
                    feedback.insert("1.0", "Writing grading failed. Check your AI provider settings and try again.")
                    feedback.configure(state="disabled")

                run_background_task(
                    self,
                    "AI grading request" if is_ai_rubric else "writing grading",
                    lambda: self.grader.grade_writing(request),
                    finish,
                    on_error=fail,
                    disabled_widgets=[button_getter()],
                )

            grade_button = PrimaryButton(card, "Grade with AI" if is_ai_rubric else "Grade Writing", command=grade)
            grade_button.grid(
                row=answer_row + 3,
                column=0,
                sticky="ew",
                padx=theme.PAD_LG,
                pady=(0, theme.PAD_SM),
            )
            row += 1

    def _render_speaking(self, parent) -> None:
        if not self.lesson.speaking_prompts:
            self._empty_state(parent, "No speaking prompt has been added for this lesson yet.")
            return
        row = self._section_title(parent, 0, "Speaking Practice", "Record when ready. Speech tools load only when you ask for them.")
        for prompt in self.lesson.speaking_prompts:
            card = make_card(parent, row, padx=0, pady=theme.PAD_SM)
            card.grid_columnconfigure(0, weight=1)
            ctk.CTkLabel(card, text=prompt.prompt, text_color=theme.TEXT_SECONDARY, anchor="w").grid(
                row=0, column=0, sticky="ew", padx=theme.PAD_LG, pady=(theme.PAD_LG, 2)
            )
            ctk.CTkLabel(
                card,
                text=prompt.target_text,
                text_color=theme.TEXT_PRIMARY,
                font=theme.font(theme.FONT_HEADING, "bold"),
                anchor="w",
                wraplength=840,
                justify="left",
            ).grid(row=1, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))
            audio_status = ctk.StringVar(value="")
            SecondaryButton(
                card,
                "Play Example",
                command=lambda text=prompt.target_text, prompt_id=prompt.id: self.app.play_text_async(
                    text,
                    prompt_id,
                    on_status=audio_status.set,
                ),
            ).grid(row=2, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))
            ctk.CTkLabel(card, textvariable=audio_status, text_color=theme.TEXT_SECONDARY, anchor="w").grid(
                row=3, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM)
            )
            status = ctk.StringVar(value=f"{self.app.recorder.status_message()} {self.app.transcriber.status_message()}")
            ctk.CTkLabel(card, textvariable=status, text_color=theme.TEXT_SECONDARY, anchor="w", wraplength=840, justify="left").grid(
                row=4, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM)
            )
            transcript = ctk.CTkTextbox(card, height=76, wrap="word", font=theme.font(theme.FONT_BODY))
            transcript.grid(row=5, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))
            saved_transcript = self._saved_answer("speaking", prompt.id)
            if saved_transcript:
                transcript.insert("1.0", saved_transcript)
            self._bind_text_draft(transcript, "speaking", prompt.id)
            attach_accent_selector(card, transcript, 6, padx=theme.PAD_LG)
            result = ctk.CTkTextbox(card, height=118, wrap="word", font=theme.font(theme.FONT_BODY))
            result.grid(row=9, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_LG))
            result.insert("1.0", "Record or type a transcript, then score it.")
            result.configure(state="disabled")
            buttons = ctk.CTkFrame(card, fg_color="transparent")
            buttons.grid(row=7, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))
            buttons.grid_columnconfigure((0, 1, 2), weight=1)
            record_button_holder: dict[str, ctk.CTkButton] = {}
            recording_state: dict[str, Any] = {
                "active": False,
                "processing": False,
                "max_after_id": None,
            }
            transcription_state: dict[str, Any] = {
                "provider": None,
                "model": None,
                "context_used": False,
            }

            def start_recording(status=status, result=result, holder=record_button_holder, rec_state=recording_state) -> None:
                if rec_state.get("active") or rec_state.get("processing"):
                    return
                start_button = holder.get("start")
                stop_button = holder.get("stop")
                if start_button:
                    start_button.configure(state="disabled")
                if stop_button:
                    stop_button.configure(state="disabled")
                status.set("Preparing microphone...")

                def worker() -> None:
                    try:
                        max_duration = self.app.recorder.max_duration_seconds
                        self.app.recorder.start_recording(max_duration_seconds=max_duration)

                        def started() -> None:
                            rec_state["active"] = True
                            rec_state["processing"] = False
                            if start_button:
                                start_button.configure(state="disabled")
                            if stop_button:
                                stop_button.configure(state="normal")
                            status.set("Recording... Press Stop Recording when you are finished.")
                            rec_state["max_after_id"] = self.after(
                                int(max_duration * 1000),
                                lambda: stop_recording(max_duration_reached=True),
                            )

                        self.after(0, started)
                    except Exception as exc:
                        log_exception(self.app.root_dir / "diagnostics" / "last_speaking_error.log", exc)
                        message = str(exc) or "Speech recording or transcription is unavailable."

                        def fail() -> None:
                            rec_state["active"] = False
                            rec_state["processing"] = False
                            if start_button:
                                start_button.configure(state="normal")
                            if stop_button:
                                stop_button.configure(state="disabled")
                            status.set(message)
                            result.configure(state="normal")
                            result.delete("1.0", "end")
                            result.insert("1.0", message)
                            result.configure(state="disabled")

                        self.after(0, fail)

                threading.Thread(target=worker, daemon=True).start()

            def stop_recording(
                max_duration_reached: bool = False,
                transcript=transcript,
                status=status,
                result=result,
                holder=record_button_holder,
                prompt=prompt,
                state=transcription_state,
                rec_state=recording_state,
            ) -> None:
                if not rec_state.get("active") or rec_state.get("processing"):
                    return
                rec_state["active"] = False
                rec_state["processing"] = True
                after_id = rec_state.get("max_after_id")
                if after_id is not None:
                    try:
                        self.after_cancel(after_id)
                    except Exception:
                        pass
                    rec_state["max_after_id"] = None
                start_button = holder.get("start")
                stop_button = holder.get("stop")
                if start_button:
                    start_button.configure(state="disabled")
                if stop_button:
                    stop_button.configure(state="disabled")
                if max_duration_reached:
                    status.set("Recording stopped after the maximum duration. Preparing transcript...")
                else:
                    status.set("Stopping recording. Preparing transcript...")

                def worker() -> None:
                    audio_path = None
                    try:
                        context = build_transcription_context(self.app.course, self.unit, self.lesson, prompt)
                        audio_path = self.app.recorder.stop_recording()
                        self.after(0, lambda: status.set("Speech model is loading. This may take a few minutes the first time."))
                        transcription_start = time.perf_counter()
                        transcription = self.app.transcriber.transcribe(audio_path, context=context)
                        PERF_LOGGER.info(
                            "Speaking transcription for %s/%s/%s completed in %.3fs",
                            self.unit.id,
                            self.lesson.id,
                            prompt.id,
                            time.perf_counter() - transcription_start,
                        )
                        text = transcription.text
                        state.update(
                            {
                                "provider": transcription.provider,
                                "model": transcription.model_size,
                                "context_used": transcription.context_used,
                            }
                        )

                        def finish() -> None:
                            transcript.delete("1.0", "end")
                            transcript.insert("1.0", text)
                            self._save_answer_draft("speaking", prompt.id, text)
                            note = (
                                "Transcript ready. Using unit vocabulary to improve transcription."
                                if transcription.context_used
                                else "Transcript ready. Check it, then score your answer."
                            )
                            if max_duration_reached:
                                note = f"Recording stopped after the maximum duration. {note}"
                            status.set(note)

                        self.after(0, finish)
                    except Exception as exc:
                        log_exception(self.app.root_dir / "diagnostics" / "last_speaking_error.log", exc)
                        message = str(exc) or "Speech recording or transcription is unavailable."

                        def fail() -> None:
                            status.set(message)
                            result.configure(state="normal")
                            result.delete("1.0", "end")
                            result.insert("1.0", message)
                            result.configure(state="disabled")

                        self.after(0, fail)
                    finally:
                        if audio_path is not None:
                            try:
                                audio_path.unlink(missing_ok=True)
                            except Exception:
                                pass

                        def reset_buttons() -> None:
                            rec_state["active"] = False
                            rec_state["processing"] = False
                            if start_button:
                                start_button.configure(state="normal")
                            if stop_button:
                                stop_button.configure(state="disabled")

                        self.after(0, reset_buttons)

                threading.Thread(target=worker, daemon=True).start()

            def score(prompt=prompt, transcript=transcript, result=result, state=transcription_state) -> None:
                text = transcript.get("1.0", "end").strip()
                self._save_answer_draft("speaking", prompt.id, text)
                if not text:
                    result.configure(state="normal")
                    result.delete("1.0", "end")
                    result.insert("1.0", "Record or type a transcript first.")
                    result.configure(state="disabled")
                    return
                score_value = similarity_score(prompt.target_text, text)
                self.progress.save_lesson_score(self.unit.id, self.lesson.id, "speaking", score_value)
                diff_words = missing_or_changed_words(prompt.target_text, text)
                passing_score = prompt.passing_score or prompt.pass_threshold or self.lesson.thresholds.speaking
                self.progress.record_attempt(
                    self.unit.id,
                    self.lesson.id,
                    "speaking",
                    prompt.id,
                    text,
                    prompt.target_text,
                    score_value,
                    {
                        "diff": word_diff(prompt.target_text, text),
                        "machine_transcript": text,
                        "target_text": prompt.target_text,
                        "accepted_answers": prompt.accepted_answers,
                        "speaking_mode": prompt.speaking_mode,
                        "grammar_tags": prompt.grammar_tags,
                        "vocab_tags": prompt.vocab_tags,
                        "transcription_provider": state.get("provider"),
                        "transcription_model": state.get("model"),
                        "context_used": bool(state.get("context_used")),
                    },
                    passed=score_value >= passing_score,
                    machine_transcript=text,
                    target_text=prompt.target_text,
                    speaking_mode=prompt.speaking_mode,
                    transcription_provider=state.get("provider"),
                    transcription_model=state.get("model"),
                    context_used=bool(state.get("context_used")),
                )
                result.configure(state="normal")
                result.delete("1.0", "end")
                result.insert(
                    "1.0",
                    f"Similarity score: {score_value:.0f}%\nTarget: {prompt.target_text}\nTranscript: {text}\n\n"
                    f"Words to practice: {', '.join(diff_words) if diff_words else 'none'}",
                )
                result.configure(state="disabled")

            start_button = SecondaryButton(buttons, "Start Recording", command=start_recording)
            stop_button = SecondaryButton(buttons, "Stop Recording", command=stop_recording, state="disabled")
            record_button_holder["start"] = start_button
            record_button_holder["stop"] = stop_button
            start_button.grid(row=0, column=0, sticky="ew", padx=(0, theme.PAD_SM))
            stop_button.grid(row=0, column=1, sticky="ew", padx=theme.PAD_SM)
            PrimaryButton(buttons, "Score Transcript", command=score).grid(row=0, column=2, sticky="ew", padx=(theme.PAD_SM, 0))
            row += 1

    def _render_quiz(self, parent) -> None:
        if not self.lesson.quiz:
            self._empty_state(parent, "No quiz questions have been added for this lesson yet.")
            return
        row = self._section_title(parent, 0, "Mixed Review", "Use this mini quiz to prepare for the Unit Test.")
        self._render_question_activity(parent, self.lesson.quiz, row, "quiz", "lesson_quiz")

    def _is_ai_rubric_prompt(self, prompt) -> bool:
        return prompt.grading_mode.casefold() == "ai_rubric" or prompt.prompt_type.casefold() in {"open_ended_ai_rubric", "open_ended_writing"}

    def _format_writing_result(self, grade_result, prompt, user_answer: str) -> str:
        is_ai_rubric = self._is_ai_rubric_prompt(prompt)
        status = "Pass" if grade_result.is_pass else "Needs review"
        lines = [
            f"Score: {grade_result.score:.0f}% ({status})",
            f"Provider: {grade_result.provider}",
            "",
            "Your answer:",
            user_answer,
        ]
        if grade_result.summary_feedback:
            lines.extend(["", grade_result.summary_feedback])
        if grade_result.corrected_answer:
            lines.extend(["", "Corrected answer:", grade_result.corrected_answer])
        if grade_result.grammar_feedback:
            lines.extend(["", "Grammar feedback:"])
            for item in grade_result.grammar_feedback:
                detail = item.explanation or item.issue
                correction = f" -> {item.correction}" if item.correction else ""
                lines.append(f"- {item.user_fragment or item.issue}{correction}: {detail}")
        if grade_result.vocabulary_feedback:
            heading = "Vocabulary and spelling feedback:" if is_ai_rubric else "Vocabulary feedback:"
            lines.extend(["", heading])
            for item in grade_result.vocabulary_feedback:
                suggestion = f" -> {item.suggestion}" if item.suggestion else ""
                detail = item.explanation or item.issue
                lines.append(f"- {item.user_fragment or item.issue}{suggestion}: {detail}")
        if grade_result.positive_notes:
            lines.extend(["", "Positive notes:"])
            lines.extend(f"- {note}" for note in grade_result.positive_notes)
        if grade_result.retry_recommendation:
            lines.extend(["", "Retry recommendation:", grade_result.retry_recommendation])
        if not is_ai_rubric:
            examples = "\n".join(f"- {answer}" for answer in prompt.accepted_answers[:4]) or "- No accepted examples provided."
            lines.extend(["", "Accepted examples:", examples])
        return "\n".join(lines)


class UnitTestView(ViewFrame):
    def __init__(
        self,
        master,
        app,
        unit: Unit,
        progress: ProgressService,
        scoring: ScoringService,
        grader: WritingGrader,
    ):
        super().__init__(master)
        self.app = app
        self.unit = unit
        self.progress = progress
        self.scoring = scoring
        self.grader = grader
        self.render()

    def _saved_answer(self, prompt_id: str) -> str | None:
        return self.progress.get_activity_draft(self.unit.id, self.unit.unit_test.id, "unit_test", prompt_id)

    def _save_answer_draft(self, prompt_id: str, user_answer: str) -> None:
        self.progress.save_activity_draft(self.unit.id, self.unit.unit_test.id, "unit_test", prompt_id, user_answer)

    def _bind_var_draft(self, var: ctk.StringVar, prompt_id: str) -> None:
        var.trace_add("write", lambda *_: self._save_answer_draft(prompt_id, var.get()))

    def render(self) -> None:
        self.grid_rowconfigure(3, weight=1)
        header = ctk.CTkFrame(self, fg_color=theme.CARD_BG, border_color=theme.BORDER, border_width=1, corner_radius=theme.RADIUS_LG)
        header.grid(row=0, column=0, sticky="ew", padx=theme.PAD_LG, pady=(theme.PAD_LG, theme.PAD_MD))
        header.grid_columnconfigure(1, weight=1)
        SecondaryButton(header, "Back", width=88, command=lambda: self.app.show_unit(self.unit.id)).grid(
            row=0, column=0, rowspan=2, padx=theme.PAD_LG, pady=theme.PAD_LG
        )
        ctk.CTkLabel(
            header,
            text=f"Lesson 8: {self.unit.unit_test.title}",
            font=theme.font(theme.FONT_TITLE, "bold"),
            text_color=theme.TEXT_PRIMARY,
            anchor="w",
        ).grid(row=0, column=1, sticky="ew", padx=(0, theme.PAD_MD), pady=(theme.PAD_LG, 2))
        test_note = (
            (
                "Placeholder test for development only. "
                f"Future target: {self.unit.unit_test.target_question_count} questions, "
                f"difficulty {self.unit.unit_test.difficulty_target}/10, "
                f"passing score {self.unit.unit_test.passing_score:.0f}%."
            )
            if self.unit.unit_test.placeholder
            else (
                f"{self.unit.unit_test.target_question_count}-question unit test. "
                f"Passing score: {self.unit.unit_test.passing_score:.0f}%."
            )
        )
        ctk.CTkLabel(
            header,
            text=test_note,
            text_color=theme.TEXT_SECONDARY,
            anchor="w",
            wraplength=820,
            justify="left",
        ).grid(row=1, column=1, sticky="ew", padx=(0, theme.PAD_MD), pady=(0, theme.PAD_LG))
        if not self.progress.unit_test_unlocked(self.unit):
            PillBadge(header, "Locked", "locked").grid(row=0, column=2, rowspan=2, padx=theme.PAD_LG, pady=theme.PAD_LG)
            locked = make_card(self, 1, padx=theme.PAD_LG, pady=0)
            ctk.CTkLabel(
                locked,
                text="Complete Lessons 1-7 to unlock the Unit Test.",
                text_color=theme.WARNING,
                font=theme.font(theme.FONT_SUBHEADING, "bold"),
                anchor="w",
                wraplength=820,
                justify="left",
            ).grid(row=0, column=0, sticky="ew", padx=theme.PAD_LG, pady=theme.PAD_LG)
            return
        PillBadge(header, "Ready", "ready").grid(row=0, column=2, rowspan=2, padx=theme.PAD_LG, pady=theme.PAD_LG)

        frame = ctk.CTkScrollableFrame(self, fg_color="transparent")
        frame.grid(row=3, column=0, sticky="nsew", padx=theme.PAD_LG, pady=(0, theme.PAD_LG))
        frame.grid_columnconfigure(0, weight=1)
        answer_vars: dict[str, ctk.StringVar] = {}
        row = 0
        if self.unit.unit_test.questions:
            for question in self.unit.unit_test.questions:
                card = make_card(frame, row, padx=0, pady=theme.PAD_SM)
                ctk.CTkLabel(card, text=question.prompt, anchor="w", wraplength=840, justify="left").grid(
                    row=0, column=0, sticky="ew", padx=theme.PAD_LG, pady=(theme.PAD_LG, theme.PAD_SM)
                )
                if question.choices or question.type == "true_false":
                    values = question.choices if question.choices else ["true", "false"]
                    saved_answer = self._saved_answer(question.id)
                    initial_answer = saved_answer if saved_answer in ["Select", *values] else "Select"
                    var = ctk.StringVar(value=initial_answer)
                    answer_vars[question.id] = var
                    self._bind_var_draft(var, question.id)
                    ctk.CTkOptionMenu(card, values=["Select", *values], variable=var).grid(
                        row=1, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_LG)
                    )
                else:
                    saved_answer = self._saved_answer(question.id)
                    var = ctk.StringVar(value=saved_answer if saved_answer is not None else "")
                    answer_vars[question.id] = var
                    self._bind_var_draft(var, question.id)
                    entry = ctk.CTkEntry(card, textvariable=var)
                    entry.grid(row=1, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))
                    attach_accent_selector(card, entry, 2, padx=theme.PAD_LG, pady=(0, theme.PAD_LG))
                row += 1
        else:
            self._unit_test_empty_state(frame, "No unit test questions have been added yet.", row)
            row += 1

        result = ctk.CTkTextbox(frame, height=360, wrap="word")
        result.grid(row=row + 1, column=0, sticky="ew", padx=0, pady=theme.PAD_MD)

        def submit() -> None:
            if not self.unit.unit_test.questions:
                result.delete("1.0", "end")
                result.insert("1.0", "This unit test has no scorable content yet.")
                return
            question_report = self.scoring.score_questions(
                self.unit.unit_test.questions,
                {qid: var.get() for qid, var in answer_vars.items()},
            )
            overall = question_report.score
            answers = {qid: var.get() for qid, var in answer_vars.items()}
            for detail in question_report.results:
                self._save_answer_draft(detail.question_id, detail.user_answer)
                self.progress.record_attempt(
                    self.unit.id,
                    self.unit.unit_test.id,
                    "unit_test",
                    detail.question_id,
                    detail.user_answer,
                    detail.expected,
                    detail.score / detail.max_score * 100 if detail.max_score else 0,
                    {"correct": detail.correct, "feedback": detail.feedback},
                    passed=detail.correct,
                )
            passed = self.progress.save_unit_test_score(
                self.unit.id,
                overall,
                {"questions_score": question_report.score},
            )
            export_note = ""
            if passed and self.progress.last_srs_export_result is not None:
                export_note = f"\nSRS: {self.progress.last_srs_export_result.message}"
            result.delete("1.0", "end")
            result.insert(
                "1.0",
                f"{format_quiz_result_summary(build_quiz_result_summary(self.unit.unit_test.questions, answers, question_report))}\n\n"
                f"Result: {'Passed' if passed else 'Needs retry'}"
                f"{export_note}",
            )

        PrimaryButton(
            frame,
            text="Submit Unit Test",
            command=submit,
            state="normal" if self.unit.unit_test.questions else "disabled",
        ).grid(row=row, column=0, sticky="ew", padx=0, pady=theme.PAD_SM)

    def _unit_test_empty_state(self, parent, message: str, row: int) -> None:
        ctk.CTkLabel(
            parent,
            text=message,
            text_color=theme.WARNING,
            anchor="w",
            wraplength=850,
            justify="left",
        ).grid(row=row, column=0, sticky="ew", padx=theme.PAD_LG, pady=theme.PAD_MD)
