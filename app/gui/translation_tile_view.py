from __future__ import annotations

import random

import customtkinter as ctk

from app.core.models import Course, Unit
from app.core.progress_service import ProgressService
from app.core.translation_tiles import (
    TranslationTileGradeResult,
    TranslationTilePrompt,
    TranslationTileService,
    grade_translation_text_prompt,
    grade_translation_tile_prompt,
)
from app.gui import theme
from app.gui.accented_input_helper import attach_accent_selector
from app.gui.background_tasks import run_background_task
from app.gui.components import DangerButton, EmptyStateCard, MiniProgressBar, PrimaryButton
from app.gui.widgets import ViewFrame, clear_frame, defer_destroy, swap_children


LEVEL_OPTIONS = ("A1", "A2", "B1", "B2")
TILE_MODE = "Tiles"
TYPING_MODE = "Typing"
# Minimum width for the typing answer box so the full Hungarian accented-letter
# keyboard (10 buttons) is always visible, even when the English prompt is short.
TYPING_ANSWER_MIN_WIDTH = 540
TILE_ANSWER_MIN_WIDTH = 640
SELECTED_TILE_COLUMNS = 3
BANK_TILE_COLUMNS = 4


class TranslationTilePracticeView(ViewFrame):
    def __init__(
        self,
        master,
        app,
        course: Course,
        progress: ProgressService,
        service: TranslationTileService,
        initial_unit_id: str | None = None,
    ) -> None:
        super().__init__(master)
        self.app = app
        self.course = course
        self.progress = progress
        self.service = service
        self.all_prompts: list[TranslationTilePrompt] = []
        self._loading_prompts = True
        self._load_error = ""
        self._initial_unit_id = initial_unit_id
        self.group_key_to_prompts: dict[str, list[TranslationTilePrompt]] = {}
        self.group_var = ctk.StringVar(value="")
        self.mode_var = ctk.StringVar(value=TILE_MODE)
        self.typed_answer = ctk.StringVar(value="")
        self.typed_answer.trace_add("write", self._typing_answer_changed)
        self.current_group_key = LEVEL_OPTIONS[0]
        self.current_index = 0
        self.available_indices: list[int] = []
        self.selected_indices: list[int] = []
        self.tile_order_positions: dict[int, int] = {}
        self.checked_result: TranslationTileGradeResult | None = None
        self.exercise: ctk.CTkFrame | None = None
        self.footer: ctk.CTkFrame | None = None
        self._footer_check_button: ctk.CTkButton | None = None
        self.progress_label: ctk.StringVar | None = None
        self.prompt_label: ctk.StringVar | None = None
        self.progress_bar: MiniProgressBar | None = None
        self.render()
        run_background_task(
            self,
            "translation tile prompt load",
            self.service.list_ready_prompts,
            self._finish_prompt_load,
            on_error=self._finish_prompt_load_error,
        )

    def _typing_answer_changed(self, *_args) -> None:
        if not self._is_typing_mode() or self.checked_result is not None or self.footer is None:
            return
        button = self._footer_check_button
        if button is not None and button.winfo_exists():
            button.configure(state="normal" if self.typed_answer.get().strip() else "disabled")

    def render(self) -> None:
        clear_frame(self)
        self.grid_rowconfigure(0, weight=0)
        self.grid_rowconfigure(1, weight=1)
        self.grid_rowconfigure(2, weight=0)
        self.grid_columnconfigure(0, weight=1)

        if self._loading_prompts:
            self._render_loading_state()
            return
        if self._load_error:
            self._render_load_error()
            return
        if not self.all_prompts:
            self._render_empty_state()
            return

        self._render_topbar()
        self.exercise = ctk.CTkFrame(self, fg_color="transparent")
        self.exercise.grid(row=1, column=0, sticky="nsew", padx=theme.PAD_XL, pady=(0, theme.PAD_MD))
        self.exercise.grid_columnconfigure(0, weight=1)
        self.exercise.grid_rowconfigure(0, weight=1)
        self.footer = ctk.CTkFrame(
            self,
            fg_color=theme.APP_BG,
            corner_radius=0,
            border_color=theme.BORDER,
            border_width=1,
            height=110,
        )
        self.footer.grid(row=2, column=0, sticky="ew")
        self.footer.grid_propagate(False)
        self._render_exercise()

    def _render_loading_state(self) -> None:
        frame = ctk.CTkFrame(self, fg_color="transparent")
        frame.grid(row=0, column=0, sticky="nsew", padx=theme.PAD_XL, pady=theme.PAD_XL)
        frame.grid_columnconfigure(0, weight=1)
        EmptyStateCard(
            frame,
            title="Loading translation prompts",
            message="Preparing local sentence-builder practice...",
        ).grid(row=0, column=0, sticky="ew")

    def _render_load_error(self) -> None:
        frame = ctk.CTkFrame(self, fg_color="transparent")
        frame.grid(row=0, column=0, sticky="nsew", padx=theme.PAD_XL, pady=theme.PAD_XL)
        frame.grid_columnconfigure(0, weight=1)
        EmptyStateCard(
            frame,
            title="Translation prompts could not load",
            message=self._load_error,
        ).grid(row=0, column=0, sticky="ew")
        PrimaryButton(frame, "Open Import", command=self.app.show_import, width=160).grid(
            row=1, column=0, sticky="w", pady=(theme.PAD_MD, 0)
        )

    def _finish_prompt_load(self, prompts: list[TranslationTilePrompt]) -> None:
        self._loading_prompts = False
        self._load_error = ""
        self.all_prompts = prompts
        self._build_prompt_groups()
        self._select_initial_group(self._initial_unit_id)
        self._load_prompt_state()
        self.render()

    def _finish_prompt_load_error(self, exc: BaseException) -> None:
        self._loading_prompts = False
        self._load_error = str(exc) or "Translation prompt data is unavailable."
        self.render()

    def _render_empty_state(self) -> None:
        frame = ctk.CTkFrame(self, fg_color="transparent")
        frame.grid(row=0, column=0, sticky="nsew", padx=theme.PAD_XL, pady=theme.PAD_XL)
        frame.grid_columnconfigure(0, weight=1)
        EmptyStateCard(
            frame,
            title="No translation prompts",
            message="Import a ready Translation Tile workbook to practice sentence building here.",
        ).grid(row=0, column=0, sticky="ew")
        PrimaryButton(frame, "Open Import", command=self.app.show_import, width=160).grid(
            row=1, column=0, sticky="w", pady=(theme.PAD_MD, 0)
        )

    def _render_topbar(self) -> None:
        topbar = ctk.CTkFrame(self, fg_color="transparent")
        topbar.grid(row=0, column=0, sticky="ew", padx=theme.PAD_XL, pady=(theme.PAD_LG, theme.PAD_MD))
        topbar.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(
            topbar,
            text="Translation",
            text_color=theme.TEXT_PRIMARY,
            font=theme.font(theme.FONT_TITLE, "bold"),
            anchor="w",
        ).grid(row=0, column=0, sticky="w", padx=(0, theme.PAD_LG))
        self.progress_label = ctk.StringVar(value="")
        ctk.CTkLabel(
            topbar,
            textvariable=self.progress_label,
            text_color=theme.TEXT_SECONDARY,
            anchor="w",
        ).grid(row=0, column=1, sticky="w")
        self.prompt_label = ctk.StringVar(value="")
        ctk.CTkLabel(
            topbar,
            textvariable=self.prompt_label,
            text_color=theme.MUTED,
            font=theme.font(theme.FONT_SMALL, "bold"),
        ).grid(row=0, column=2, sticky="e", padx=(theme.PAD_MD, theme.PAD_SM))
        selector = ctk.CTkSegmentedButton(
            topbar,
            values=list(LEVEL_OPTIONS),
            variable=self.group_var,
            command=lambda _value: self._change_group(),
        )
        selector.grid(row=0, column=3, sticky="e", padx=(0, theme.PAD_SM))
        mode_selector = ctk.CTkSegmentedButton(
            topbar,
            values=[TILE_MODE, TYPING_MODE],
            variable=self.mode_var,
            command=lambda _value: self._change_mode(),
        )
        mode_selector.grid(row=0, column=4, sticky="e")
        self.progress_bar = MiniProgressBar(topbar, 0)
        self.progress_bar.grid(row=1, column=0, columnspan=5, sticky="ew", pady=(theme.PAD_SM, 0))

    def _render_exercise(self) -> None:
        assert self.exercise is not None
        swap_children(self.exercise, self._build_exercise)

    def _build_exercise(self) -> None:
        assert self.exercise is not None
        assert self.footer is not None
        prompts = self._current_prompts()
        if not prompts:
            self._render_empty_group()
            return

        self.current_index = min(self.current_index, len(prompts) - 1)
        prompt = prompts[self.current_index]
        self._update_progress_header()

        stage = ctk.CTkFrame(self.exercise, fg_color="transparent")
        stage.grid(row=0, column=0, sticky="new", padx=theme.PAD_LG, pady=(theme.PAD_MD, 0))
        stage.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            stage,
            text="Write this in Hungarian",
            text_color=theme.TEXT_PRIMARY,
            font=theme.font(30, "bold"),
        ).grid(row=0, column=0, sticky="ew", pady=(0, theme.PAD_LG))

        bubble = ctk.CTkFrame(
            stage,
            fg_color=theme.CARD_BG,
            border_color=theme.BORDER,
            border_width=2,
            corner_radius=theme.RADIUS_LG,
        )
        bubble.grid(row=1, column=0, sticky="ew", padx=theme.PAD_XL, pady=(0, theme.PAD_LG))
        bubble.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            bubble,
            text=prompt.english_prompt,
            text_color=theme.TEXT_PRIMARY,
            font=theme.font(theme.FONT_HEADING, "bold"),
            wraplength=760,
            justify="center",
        ).grid(row=0, column=0, sticky="ew", padx=theme.PAD_XL, pady=theme.PAD_LG)

        answer_area = ctk.CTkFrame(
            stage,
            fg_color="transparent",
            border_color=theme.BORDER,
            border_width=1,
            corner_radius=0,
            height=128 if self._is_typing_mode() else 156,
        )
        answer_area.grid(row=2, column=0, sticky="ew", padx=theme.PAD_XL, pady=(0, theme.PAD_LG))
        answer_area.grid_propagate(False)
        answer_area.grid_columnconfigure(0, weight=1)
        if self._is_typing_mode():
            # Keep the box wide enough that the accented-letter keyboard never clips.
            answer_area.configure(width=TYPING_ANSWER_MIN_WIDTH)
            answer_entry = ctk.CTkEntry(
                answer_area,
                textvariable=self.typed_answer,
                placeholder_text="Type the Hungarian sentence",
                font=theme.font(theme.FONT_BODY_LARGE),
                height=42,
            )
            answer_entry.grid(row=0, column=0, sticky="ew", padx=theme.PAD_MD, pady=(theme.PAD_MD, theme.PAD_SM))
            if self.checked_result is not None:
                answer_entry.configure(state="disabled")
            attach_accent_selector(
                answer_area,
                answer_entry,
                1,
                padx=theme.PAD_MD,
                pady=(0, theme.PAD_SM),
                sticky="ew",
            )
        else:
            answer_area.configure(width=TILE_ANSWER_MIN_WIDTH)
            selected_scroll = ctk.CTkScrollableFrame(
                answer_area,
                fg_color="transparent",
                height=128,
                corner_radius=0,
                scrollbar_button_color=theme.BORDER,
                scrollbar_button_hover_color=theme.PRIMARY,
            )
            selected_scroll.grid(row=0, column=0, sticky="nsew", padx=theme.PAD_SM, pady=theme.PAD_SM)
            selected_scroll.grid_columnconfigure(0, weight=1)
            selected_flow = ctk.CTkFrame(selected_scroll, fg_color="transparent")
            selected_flow.grid(row=0, column=0, sticky="n")
            self._render_tile_flow(
                selected_flow,
                prompt,
                self.selected_indices,
                selected=True,
                max_columns=SELECTED_TILE_COLUMNS,
            )

            bank_flow = ctk.CTkFrame(stage, fg_color="transparent")
            bank_flow.grid(row=3, column=0, sticky="n", padx=theme.PAD_XL, pady=(0, theme.PAD_MD))
            self._render_tile_flow(
                bank_flow,
                prompt,
                self.available_indices,
                selected=False,
                max_columns=BANK_TILE_COLUMNS,
            )

        self._render_footer(prompt)

    def _render_empty_group(self) -> None:
        assert self.exercise is not None
        assert self.footer is not None
        self._footer_check_button = None
        for child in list(self.footer.winfo_children()):
            defer_destroy(child)
        EmptyStateCard(
            self.exercise,
            title="No prompts in this set",
            message="Choose another translation prompt set from the selector above.",
        ).grid(row=0, column=0, sticky="ew", padx=theme.PAD_XL, pady=theme.PAD_XL)
        self._update_progress_header()

    def _render_footer(self, prompt: TranslationTilePrompt) -> None:
        assert self.footer is not None
        swap_children(self.footer, lambda: self._build_footer(prompt))

    def _build_footer(self, prompt: TranslationTilePrompt) -> None:
        assert self.footer is not None
        self._footer_check_button = None
        result = self.checked_result
        if result is None:
            self.footer.configure(fg_color=theme.APP_BG)
        else:
            self.footer.configure(fg_color=theme.SOFT_MINT if result.is_correct else theme.SOFT_PINK)
        self.footer.grid_columnconfigure(0, weight=1)
        self.footer.grid_columnconfigure(1, weight=0)

        if result is not None:
            text = "Correct" if result.is_correct else self._correct_answer_text(result)
            color = theme.SUCCESS if result.is_correct else theme.DANGER
            ctk.CTkLabel(
                self.footer,
                text=text,
                text_color=color,
                font=theme.font(theme.FONT_SUBHEADING, "bold"),
                anchor="w",
                wraplength=760,
                justify="left",
            ).grid(row=0, column=0, sticky="ew", padx=theme.PAD_XL, pady=theme.PAD_LG)

        has_answer = bool(self.typed_answer.get().strip()) if self._is_typing_mode() else bool(self.selected_indices)
        button_state = "normal" if has_answer or result is not None else "disabled"
        if result is None:
            self._footer_check_button = PrimaryButton(
                self.footer,
                "Check",
                command=self._submit_current,
                state=button_state,
                width=170,
            )
            self._footer_check_button.grid(row=0, column=1, sticky="e", padx=theme.PAD_XL, pady=theme.PAD_LG)
            return

        button_cls = PrimaryButton if result.is_correct else DangerButton
        button_cls(
            self.footer,
            "Continue",
            command=self._continue_after_result,
            width=170,
        ).grid(row=0, column=1, sticky="e", padx=theme.PAD_XL, pady=theme.PAD_LG)

    def _render_tile_flow(
        self,
        parent: ctk.CTkFrame,
        prompt: TranslationTilePrompt,
        indices: list[int],
        *,
        selected: bool,
        max_columns: int,
    ) -> None:
        max_columns = max(1, max_columns)
        for position, tile_index in enumerate(indices):
            tile = prompt.tile_bank[tile_index]
            command = (
                (lambda idx=tile_index: self._remove_tile(idx))
                if selected
                else (lambda idx=tile_index: self._select_tile(idx))
            )
            if self.checked_result is not None:
                command = None
            self._tile_button(parent, tile.tile_text_hu, command).grid(
                row=position // max_columns,
                column=position % max_columns,
                padx=theme.PAD_SM,
                pady=theme.PAD_SM,
            )

    def _tile_button(self, parent: ctk.CTkFrame, text: str, command):
        return ctk.CTkButton(
            parent,
            text=text,
            command=command,
            width=self._tile_width(text),
            height=48,
            fg_color=theme.CARD_BG,
            hover_color=theme.SOFT_BLUE,
            border_width=2,
            border_color=theme.BORDER,
            corner_radius=theme.RADIUS_MD,
            text_color=theme.TEXT_PRIMARY,
            font=theme.font(17, "bold"),
        )

    def _tile_width(self, text: str) -> int:
        return min(190, max(64, 30 + len(text) * 11))

    def _select_tile(self, tile_index: int) -> None:
        if self.checked_result is not None or tile_index not in self.available_indices:
            return
        self.available_indices.remove(tile_index)
        self.selected_indices.append(tile_index)
        self._render_exercise()

    def _remove_tile(self, tile_index: int) -> None:
        if self.checked_result is not None or tile_index not in self.selected_indices:
            return
        self.selected_indices.remove(tile_index)
        self.available_indices.append(tile_index)
        self.available_indices.sort(key=lambda idx: self.tile_order_positions.get(idx, idx))
        self._render_exercise()

    def _submit_current(self) -> None:
        prompt = self._current_prompt()
        if prompt is None:
            return
        if self._is_typing_mode():
            if not self.typed_answer.get().strip():
                return
            result = grade_translation_text_prompt(prompt, self.typed_answer.get())
        else:
            if not self.selected_indices:
                return
            selected_tiles = [prompt.tile_bank[index].tile_text_hu for index in self.selected_indices]
            result = grade_translation_tile_prompt(prompt, selected_tiles)
        self.progress.record_translation_tile_result(self._progress_unit_id(prompt), result)
        self.checked_result = result
        self._render_exercise()

    def _continue_after_result(self) -> None:
        prompts = self._current_prompts()
        if not prompts:
            return
        self.current_index = self._next_prompt_index(prompts)
        self._load_prompt_state()
        self._render_exercise()

    def _change_group(self) -> None:
        self.current_group_key = self._normalized_level(self.group_var.get())
        self.current_index = self._first_unpassed_prompt_index(self._current_prompts())
        self._load_prompt_state()
        if self.exercise is None or self.footer is None:
            return
        self._render_exercise()

    def _change_mode(self) -> None:
        self._load_prompt_state()
        if self.exercise is None or self.footer is None:
            return
        self._render_exercise()

    def _build_prompt_groups(self) -> None:
        grouped: dict[str, list[TranslationTilePrompt]] = {level: [] for level in LEVEL_OPTIONS}
        for prompt in self.all_prompts:
            level = self._normalized_level(prompt.cefr_level)
            if level in grouped:
                grouped[level].append(prompt)

        self.group_key_to_prompts = grouped
        for prompts in self.group_key_to_prompts.values():
            random.shuffle(prompts)

    def _select_initial_group(self, initial_unit_id: str | None) -> None:
        key = next((level for level in LEVEL_OPTIONS if self.group_key_to_prompts.get(level)), LEVEL_OPTIONS[0])
        if initial_unit_id:
            unit = self.course.find_unit(initial_unit_id)
            if unit is not None and self._normalized_level(unit.cefr_level) in LEVEL_OPTIONS:
                key = self._normalized_level(unit.cefr_level)
        self.current_group_key = key
        self.group_var.set(key)
        self.current_index = self._first_unpassed_prompt_index(self._current_prompts())

    def _load_prompt_state(self) -> None:
        prompt = self._current_prompt()
        self.checked_result = None
        self.selected_indices = []
        self.typed_answer.set("")
        if prompt is None:
            self.available_indices = []
            self.tile_order_positions = {}
            return
        self.available_indices = list(range(len(prompt.tile_bank)))
        random.Random(prompt.prompt_id).shuffle(self.available_indices)
        self.tile_order_positions = {tile_index: position for position, tile_index in enumerate(self.available_indices)}

    def _current_prompts(self) -> list[TranslationTilePrompt]:
        return self.group_key_to_prompts.get(self.current_group_key, [])

    def _current_prompt(self) -> TranslationTilePrompt | None:
        prompts = self._current_prompts()
        if not prompts:
            return None
        self.current_index = min(max(self.current_index, 0), len(prompts) - 1)
        return prompts[self.current_index]

    def _next_prompt_index(self, prompts: list[TranslationTilePrompt]) -> int:
        if len(prompts) <= 1:
            return 0
        completed = self.progress.get_completed_translation_tile_prompt_ids([prompt.prompt_id for prompt in prompts])
        for offset in range(1, len(prompts) + 1):
            candidate = (self.current_index + offset) % len(prompts)
            if prompts[candidate].prompt_id not in completed:
                return candidate
        return (self.current_index + 1) % len(prompts)

    def _first_unpassed_prompt_index(self, prompts: list[TranslationTilePrompt]) -> int:
        if not prompts:
            return 0
        completed = self.progress.get_completed_translation_tile_prompt_ids([prompt.prompt_id for prompt in prompts])
        for index, prompt in enumerate(prompts):
            if prompt.prompt_id not in completed:
                return index
        return 0

    def _update_progress_header(self) -> None:
        prompts = self._current_prompts()
        prompt_ids = [prompt.prompt_id for prompt in prompts]
        attempted = len(self.progress.get_attempted_translation_tile_prompt_ids(prompt_ids))
        completed = len(self.progress.get_completed_translation_tile_prompt_ids(prompt_ids))
        total = len(prompt_ids)
        if self.progress_label is not None:
            self.progress_label.set(f"{completed} passed / {attempted} attempted / {total} prompts")
        if self.prompt_label is not None:
            self.prompt_label.set(f"{self.current_index + 1} of {total}" if total else "")
        if self.progress_bar is not None and self.progress_bar.winfo_exists():
            self.progress_bar.set((completed / total) if total else 0)

    def _is_typing_mode(self) -> bool:
        return self.mode_var.get() == TYPING_MODE

    def _normalized_level(self, level: str) -> str:
        value = str(level or "").strip().upper()
        return value if value in LEVEL_OPTIONS else LEVEL_OPTIONS[0]

    def _unit_for_prompt(self, prompt: TranslationTilePrompt) -> Unit | None:
        if prompt.unit_id:
            unit = self.course.find_unit(prompt.unit_id)
            if unit is not None:
                return unit
        if prompt.unit_number:
            return next(
                (unit for unit in self.course.units if (unit.unit_number or unit.number) == prompt.unit_number),
                None,
            )
        return None

    def _progress_unit_id(self, prompt: TranslationTilePrompt) -> str:
        unit = self._unit_for_prompt(prompt)
        if unit is not None:
            return unit.id
        if prompt.unit_id:
            return prompt.unit_id
        if prompt.unit_number:
            return f"unit_number:{prompt.unit_number}"
        return "translation"

    def _correct_answer_text(self, result: TranslationTileGradeResult) -> str:
        accepted_answer = result.accepted_answer_texts[0] if result.accepted_answer_texts else ""
        if accepted_answer:
            return f"Correct answer: {accepted_answer}"
        accepted_sequence = result.accepted_sequences[0] if result.accepted_sequences else []
        return f"Correct answer: {' '.join(accepted_sequence)}"
