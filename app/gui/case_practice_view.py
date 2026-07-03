from __future__ import annotations

import customtkinter as ctk

from app.core.noun_case_database_validation import validate_noun_case_database
from app.core.noun_possessive_database import PERSON_LABELS, PERSON_ORDER
from app.core.noun_possessive_database_validation import validate_noun_possessive_database
from app.core.noun_case_practice import (
    BOTH_MODE,
    CASE_LABELS,
    NON_POSSESSIVE_MODE,
    NUMBER_LABELS,
    PLURAL_MODE,
    POSSESSIVE_MODE,
    POSSESSIVE_MODE_LABELS,
    SINGULAR_MODE,
    NounCasePracticeEngine,
    NounCasePracticeSelection,
)
from app.core.noun_case_database import NounCaseFormSlot
from app.gui import theme
from app.gui.accented_input_helper import attach_accent_selector
from app.gui.components import AppCard, PrimaryButton, SecondaryButton
from app.gui.widgets import ViewFrame, swap_children


class CasePracticeView(ViewFrame):
    def __init__(self, master):
        super().__init__(master)
        self.engine = NounCasePracticeEngine()
        nouns = self.engine.list_nouns()
        self.noun_id = nouns[0].noun_id if nouns else ""
        self.number_mode = SINGULAR_MODE
        self.possessive_mode = NON_POSSESSIVE_MODE
        self.active_person = "1sg"
        self.person_vars = {
            person: ctk.BooleanVar(value=person == "1sg")
            for person in PERSON_ORDER
        }
        valid_cases = self.engine.get_valid_cases(self.noun_id, self.number_mode) if self.noun_id else []
        self.case_id = valid_cases[0] if valid_cases else "nominative"
        self.singular_answer = ctk.StringVar(value="")
        self.plural_answer = ctk.StringVar(value="")
        self.feedback = ctk.StringVar(value="")
        self.feedback_status = ctk.StringVar(value="")
        self.feedback_answer = ctk.StringVar(value="")
        self.feedback_note = ctk.StringVar(value="")
        self._noun_labels = {self._noun_label(noun.noun_id): noun.noun_id for noun in nouns}
        self._ensure_valid_selection(clear_answer=True)
        self.render()

    def render(self) -> None:
        swap_children(self, self._build_view)

    def _build_view(self) -> None:
        # Bind fresh answer variables every render. The answer entries are
        # recreated on each render, and customtkinter does not drop a destroyed
        # entry's textvariable trace, so reusing one long-lived StringVar across
        # renders would fire placeholder callbacks on dead widgets. Every render
        # path clears the answers first, so no in-progress value is lost.
        self.singular_answer = ctk.StringVar(value="")
        self.plural_answer = ctk.StringVar(value="")
        self.grid_rowconfigure(0, weight=1)
        scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        scroll.grid(row=0, column=0, sticky="nsew")
        scroll.grid_columnconfigure(0, weight=1)

        header = AppCard(scroll, accent=theme.SOFT_BLUE)
        header.grid(row=0, column=0, sticky="ew", pady=(0, theme.PAD_MD))
        header.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            header,
            text="Case Endings",
            text_color=theme.TEXT_PRIMARY,
            font=theme.font(30, "bold"),
            anchor="w",
        ).grid(row=0, column=0, sticky="ew", padx=theme.PAD_XL, pady=(theme.PAD_XL, 2))
        ctk.CTkLabel(
            header,
            text=(
                "Practice verified Hungarian plain case forms, possessive forms, "
                "and supported possessive case forms."
            ),
            text_color=theme.TEXT_SECONDARY,
            anchor="w",
            wraplength=880,
            justify="left",
        ).grid(row=1, column=0, sticky="ew", padx=theme.PAD_XL, pady=(0, theme.PAD_LG))

        controls = AppCard(scroll, title="Practice Setup")
        controls.grid(row=1, column=0, sticky="ew", pady=(0, theme.PAD_MD))
        controls.grid_columnconfigure(0, weight=1)
        self._case_selector(controls, 2)
        self._number_selector(controls, 3)
        self._possessive_selector(controls, 4)
        self._person_selector(controls, 5)
        self._noun_selector(controls, 6)

        self._practice_card(scroll, 2)
        self._validation_summary(scroll, 3)

    def _case_selector(self, parent, row: int) -> None:
        valid_cases = (
            self.engine.get_valid_cases(
                self.noun_id,
                self.number_mode,
                self.possessive_mode,
                self._selected_persons(),
            )
            if self.noun_id
            else []
        )
        labels = {self._case_label(case_id): case_id for case_id in valid_cases}
        self._selector_row(
            parent,
            row,
            "Case",
            labels,
            self._case_label(self.case_id) if self.case_id in valid_cases else "",
            self._set_case,
            "No verified cases",
        )

    def _number_selector(self, parent, row: int) -> None:
        valid_modes = (
            self.engine.get_valid_number_modes(
                self.noun_id,
                self.case_id,
                self.possessive_mode,
                self._selected_persons(),
            )
            if self.noun_id
            else []
        )
        labels = {self._number_label(mode): mode for mode in valid_modes}
        self._selector_row(
            parent,
            row,
            "Number",
            labels,
            self._number_label(self.number_mode) if self.number_mode in valid_modes else "",
            self._set_number_mode,
            "No verified numbers",
        )

    def _possessive_selector(self, parent, row: int) -> None:
        labels = {label: mode for mode, label in POSSESSIVE_MODE_LABELS.items()}
        self._selector_row(
            parent,
            row,
            "Possessive",
            labels,
            POSSESSIVE_MODE_LABELS.get(self.possessive_mode, POSSESSIVE_MODE_LABELS[NON_POSSESSIVE_MODE]),
            self._set_possessive_mode,
            "No possessive modes",
        )

    def _person_selector(self, parent, row: int) -> None:
        enabled = self.possessive_mode == POSSESSIVE_MODE
        frame = ctk.CTkFrame(parent, fg_color="transparent")
        frame.grid(row=row, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))
        frame.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(
            frame,
            text="Person",
            text_color=theme.TEXT_SECONDARY if enabled else theme.LOCKED_TEXT,
            anchor="w",
            width=150,
        ).grid(row=0, column=0, sticky="nw")
        options = ctk.CTkFrame(frame, fg_color="transparent")
        options.grid(row=0, column=1, sticky="ew")
        options.grid_columnconfigure((0, 1, 2), weight=1)
        state = "normal" if enabled else "disabled"
        for index, person in enumerate(PERSON_ORDER):
            checkbox = ctk.CTkCheckBox(
                options,
                text=PERSON_LABELS[person],
                variable=self.person_vars[person],
                command=self._set_person_selection,
                state=state,
                text_color=theme.TEXT_SECONDARY if enabled else theme.LOCKED_TEXT,
                fg_color=theme.PRIMARY,
                hover_color=theme.PRIMARY_HOVER,
                border_color=theme.BORDER,
            )
            checkbox.grid(
                row=index // 3,
                column=index % 3,
                sticky="w",
                padx=(0, theme.PAD_MD),
                pady=(0, theme.PAD_XS),
            )

    def _noun_selector(self, parent, row: int) -> None:
        self._selector_row(
            parent,
            row,
            "Noun",
            self._noun_labels,
            self._noun_label(self.noun_id) if self.noun_id else "",
            self._set_noun,
            "No nouns available",
        )

    def _selector_row(
        self,
        parent,
        row: int,
        label: str,
        label_to_value: dict[str, str],
        current_label: str,
        setter,
        empty_label: str,
    ) -> None:
        frame = ctk.CTkFrame(parent, fg_color="transparent")
        frame.grid(row=row, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))
        frame.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(frame, text=label, text_color=theme.TEXT_SECONDARY, anchor="w", width=150).grid(
            row=0,
            column=0,
            sticky="w",
        )
        values = list(label_to_value) or [empty_label]
        selected = ctk.StringVar(value=current_label if current_label in values else values[0])

        def choose(option_label: str) -> None:
            if option_label not in label_to_value:
                return
            setter(label_to_value[option_label])

        ctk.CTkOptionMenu(frame, values=values, variable=selected, command=choose).grid(
            row=0,
            column=1,
            sticky="ew",
        )

    def _practice_card(self, parent, row: int) -> None:
        card = AppCard(parent, title="Practice Card")
        card.grid(row=row, column=0, sticky="ew", pady=(0, theme.PAD_MD))
        card.grid_columnconfigure(0, weight=3)
        card.grid_columnconfigure(1, weight=2)

        if not self.noun_id:
            ctk.CTkLabel(
                card,
                text="No noun case database entries are available.",
                text_color=theme.WARNING,
                anchor="w",
            ).grid(row=2, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_LG))
            return

        noun = self.engine.get_noun(self.noun_id)
        selection = self._selection()
        correct = self.engine.get_correct_form(selection)
        ctk.CTkLabel(
            card,
            text=f"Noun: {noun.lemma} - {noun.english_gloss}",
            text_color=theme.TEXT_PRIMARY,
            font=theme.font(theme.FONT_HEADING, "bold"),
            anchor="w",
        ).grid(row=2, column=0, sticky="ew", padx=(theme.PAD_LG, theme.PAD_SM), pady=(0, 2))
        ctk.CTkLabel(
            card,
            text=self._metadata_text(),
            text_color=theme.MUTED,
            font=theme.font(theme.FONT_SMALL, "bold"),
            anchor="w",
            justify="left",
        ).grid(row=3, column=0, sticky="ew", padx=(theme.PAD_LG, theme.PAD_SM), pady=(0, theme.PAD_SM))
        ctk.CTkLabel(
            card,
            text=self._instruction_text(),
            text_color=theme.TEXT_SECONDARY,
            anchor="w",
            wraplength=640,
            justify="left",
        ).grid(row=4, column=0, sticky="ew", padx=(theme.PAD_LG, theme.PAD_SM), pady=(0, theme.PAD_MD))
        self._answer_panel(card, row=2, rowspan=9)

        if correct is None:
            ctk.CTkLabel(
                card,
                text="No verified form is available for this combination.",
                text_color=theme.WARNING,
                anchor="w",
                wraplength=640,
                justify="left",
            ).grid(row=5, column=0, sticky="ew", padx=(theme.PAD_LG, theme.PAD_SM), pady=(0, theme.PAD_LG))
            return

        current_row = 5
        if self.number_mode == BOTH_MODE:
            singular_entry = ctk.CTkEntry(
                card,
                textvariable=self.singular_answer,
                placeholder_text=self._singular_placeholder(),
            )
            singular_entry.grid(row=current_row, column=0, sticky="ew", padx=(theme.PAD_LG, theme.PAD_SM), pady=(0, theme.PAD_SM))
            current_row += 1
            attach_accent_selector(card, singular_entry, current_row, padx=(theme.PAD_LG, theme.PAD_SM))
            current_row += 1
            plural_entry = ctk.CTkEntry(
                card,
                textvariable=self.plural_answer,
                placeholder_text=self._plural_placeholder(),
            )
            plural_entry.grid(row=current_row, column=0, sticky="ew", padx=(theme.PAD_LG, theme.PAD_SM), pady=(0, theme.PAD_SM))
            current_row += 1
            attach_accent_selector(card, plural_entry, current_row, padx=(theme.PAD_LG, theme.PAD_SM))
            current_row += 1
        else:
            answer_var = self.singular_answer if self.number_mode == SINGULAR_MODE else self.plural_answer
            placeholder = self._single_placeholder()
            entry = ctk.CTkEntry(card, textvariable=answer_var, placeholder_text=placeholder)
            entry.grid(
                row=current_row,
                column=0,
                sticky="ew",
                padx=(theme.PAD_LG, theme.PAD_SM),
                pady=(0, theme.PAD_SM),
            )
            current_row += 1
            attach_accent_selector(card, entry, current_row, padx=(theme.PAD_LG, theme.PAD_SM))
            current_row += 1

        actions = ctk.CTkFrame(card, fg_color="transparent")
        actions.grid(row=current_row, column=0, sticky="ew", padx=(theme.PAD_LG, theme.PAD_SM), pady=(0, theme.PAD_LG))
        actions.grid_columnconfigure((0, 1), weight=1)
        PrimaryButton(actions, "Check", command=self._check).grid(row=0, column=0, sticky="ew", padx=(0, theme.PAD_SM))
        SecondaryButton(actions, "Next", command=self._next_card).grid(row=0, column=1, sticky="ew", padx=(theme.PAD_SM, 0))

    def _answer_panel(self, parent, row: int, rowspan: int) -> None:
        panel = ctk.CTkFrame(parent, fg_color=theme.SOFT_GRAY, corner_radius=theme.RADIUS_LG)
        panel.grid(
            row=row,
            column=1,
            rowspan=rowspan,
            sticky="nsew",
            padx=(theme.PAD_MD, theme.PAD_LG),
            pady=(0, theme.PAD_LG),
        )
        panel.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            panel,
            text="Answer",
            text_color=theme.MUTED,
            font=theme.font(theme.FONT_SMALL, "bold"),
            anchor="w",
            justify="left",
        ).grid(row=0, column=0, sticky="ew", padx=theme.PAD_LG, pady=(theme.PAD_LG, theme.PAD_SM))
        ctk.CTkLabel(
            panel,
            textvariable=self.feedback_status,
            text_color=theme.TEXT_PRIMARY,
            font=theme.font(theme.FONT_BODY_LARGE, "bold"),
            anchor="w",
            justify="left",
        ).grid(row=1, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_XS))
        ctk.CTkLabel(
            panel,
            textvariable=self.feedback_answer,
            text_color=theme.PRIMARY,
            font=theme.font(28, "bold"),
            anchor="w",
            wraplength=520,
            justify="left",
        ).grid(row=2, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))
        ctk.CTkLabel(
            panel,
            textvariable=self.feedback_note,
            text_color=theme.MUTED,
            anchor="w",
            wraplength=520,
            justify="left",
        ).grid(row=3, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_LG))

    def _validation_summary(self, parent, row: int) -> None:
        report = validate_noun_case_database(self.engine.database.path)
        possessive_report = validate_noun_possessive_database(self.engine.possessive_database.path)
        card = AppCard(parent, title="Database Status")
        card.grid(row=row, column=0, sticky="ew", pady=(0, theme.PAD_MD))
        card.grid_columnconfigure(0, weight=1)
        text = (
            f"Local noun case database: {report.noun_count} nouns, schema {report.schema_version}. "
            f"{'Validation passed.' if report.ok else 'Validation needs attention.'} "
            f"Unavailable slots: {report.null_unavailable_slot_count}.\n"
            f"Local possessive database: {possessive_report.noun_count} nouns, schema "
            f"{possessive_report.schema_version}. "
            f"{'Validation passed.' if possessive_report.ok else 'Validation needs attention.'} "
            f"Unavailable values: {possessive_report.null_value_count}."
        )
        ctk.CTkLabel(
            card,
            text=text,
            text_color=theme.MUTED,
            anchor="w",
            wraplength=880,
            justify="left",
        ).grid(row=2, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_LG))

    def _selection(self) -> NounCasePracticeSelection:
        return NounCasePracticeSelection(
            noun_id=self.noun_id,
            case_id=self.case_id,
            number_mode=self.number_mode,
            possessive_mode=self.possessive_mode,
            selected_persons=tuple(self._selected_persons()),
            active_person=self.active_person if self.possessive_mode == POSSESSIVE_MODE else None,
        )

    def _set_case(self, case_id: str) -> None:
        self.case_id = case_id
        self._ensure_valid_selection(clear_answer=True)
        self.render()

    def _set_number_mode(self, number_mode: str) -> None:
        self.number_mode = number_mode
        self._ensure_valid_selection(clear_answer=True)
        self.render()

    def _set_possessive_mode(self, possessive_mode: str) -> None:
        self.possessive_mode = possessive_mode
        if self.possessive_mode == POSSESSIVE_MODE:
            self._ensure_at_least_one_person()
        else:
            self.active_person = "1sg"
        self._ensure_valid_selection(clear_answer=True)
        self.render()

    def _set_person_selection(self) -> None:
        self._ensure_at_least_one_person()
        selected = self._selected_persons()
        if self.active_person not in selected:
            self.active_person = selected[0] if selected else "1sg"
        self._ensure_valid_selection(clear_answer=True)
        self.render()

    def _set_noun(self, noun_id: str) -> None:
        self.noun_id = noun_id
        self._ensure_valid_selection(clear_answer=True)
        self.render()

    def _ensure_valid_selection(self, *, clear_answer: bool = False) -> None:
        if not self.noun_id:
            return
        selected_persons = self._selected_persons()
        for _ in range(6):
            valid_cases = self.engine.get_valid_cases(
                self.noun_id,
                self.number_mode,
                self.possessive_mode,
                selected_persons,
            )
            if self.case_id not in valid_cases and valid_cases:
                self.case_id = valid_cases[0]
            valid_modes = self.engine.get_valid_number_modes(
                self.noun_id,
                self.case_id,
                self.possessive_mode,
                selected_persons,
            )
            if self.number_mode not in valid_modes and valid_modes:
                self.number_mode = valid_modes[0]
                continue
            break
        if self.possessive_mode == POSSESSIVE_MODE:
            valid_persons = self.engine.get_valid_persons(self.noun_id, self.case_id, self.number_mode)
            selected_valid = [person for person in selected_persons if person in valid_persons]
            if selected_persons and self.active_person not in selected_valid:
                self.active_person = selected_valid[0] if selected_valid else selected_persons[0]
        if clear_answer:
            self.singular_answer.set("")
            self.plural_answer.set("")
            self._clear_feedback()

    def _clear_feedback(self) -> None:
        self.feedback.set("")
        self.feedback_status.set("")
        self.feedback_answer.set("")
        self.feedback_note.set("")

    def _set_feedback(self, status: str, answer: str = "", note: str = "") -> None:
        parts = [status]
        if answer:
            if "\n" in answer or answer.startswith(("Singular", "Plural")):
                parts.append(answer)
            else:
                parts.append(f"Correct form: {answer}")
        if note:
            parts.append(note)
        self.feedback.set("\n".join(parts))
        self.feedback_status.set(status)
        self.feedback_answer.set(answer)
        self.feedback_note.set(note)

    def _check(self) -> None:
        correct = self.engine.get_correct_form(self._selection())
        if self.number_mode == BOTH_MODE:
            if not isinstance(correct, tuple):
                self._set_feedback("No verified form is available for this combination.")
                return
            singular_result, plural_result = self.engine.grade_both_answers(
                self.singular_answer.get(),
                self.plural_answer.get(),
                correct[0],
                correct[1],
            )
            prefix = "Correct." if singular_result.correct and plural_result.correct else "Not quite."
            self._set_feedback(
                prefix,
                "\n".join(
                    [
                        f"{self._singular_result_label()}: {singular_result.correct_form}",
                        f"{self._plural_result_label()}: {plural_result.correct_form}",
                    ]
                ),
                "\n".join(
                    [
                        self._result_status_line(self._singular_result_label(), singular_result.correct),
                        self._result_status_line(self._plural_result_label(), plural_result.correct),
                    ]
                ),
            )
            return

        slot = correct if isinstance(correct, NounCaseFormSlot) else None
        answer = self.singular_answer.get() if self.number_mode == SINGULAR_MODE else self.plural_answer.get()
        result = self.engine.grade_answer(answer, slot)
        if not result.correct_form:
            self._set_feedback("No verified form is available for this combination.")
            return
        prefix = "Correct." if result.correct else "Not quite."
        self._set_feedback(prefix, result.correct_form, result.verification_note or "")

    def _next_card(self) -> None:
        current = self._selection()
        selection = None
        for _ in range(24):
            candidate = self.engine.random_selection(
                case_id=self.case_id,
                number_mode=self.number_mode,
                possessive_mode=self.possessive_mode,
                selected_persons=self._selected_persons(),
            )
            if candidate is None:
                break
            selection = candidate
            if self._card_key(candidate) != self._card_key(current):
                break
        if selection is None:
            self.singular_answer.set("")
            self.plural_answer.set("")
            self._set_feedback("No verified form is available for the current case and number choices.")
            return
        self.noun_id = selection.noun_id
        self.case_id = selection.case_id
        self.number_mode = selection.number_mode
        if selection.active_person:
            self.active_person = selection.active_person
        self._ensure_valid_selection(clear_answer=True)
        self.render()

    def _instruction_text(self) -> str:
        if self.possessive_mode == POSSESSIVE_MODE:
            if self.number_mode == BOTH_MODE:
                return "Type both Hungarian possessive case forms."
            return "Type the Hungarian possessive case form."
        if self.number_mode == PLURAL_MODE:
            return "Type the Hungarian plural case form."
        if self.number_mode == BOTH_MODE:
            return "Type both Hungarian case forms."
        return "Type the Hungarian case form."

    def _result_line(self, label: str, correct: bool, correct_form: str) -> str:
        prefix = "Correct." if correct else "Not quite."
        return f"{label}: {prefix} Correct form: {correct_form}"

    def _result_status_line(self, label: str, correct: bool) -> str:
        prefix = "Correct." if correct else "Not quite."
        return f"{label}: {prefix}"

    def _case_label(self, case_id: str) -> str:
        return CASE_LABELS.get(case_id, case_id)

    def _number_label(self, number_mode: str) -> str:
        return NUMBER_LABELS.get(number_mode, number_mode)

    def _noun_label(self, noun_id: str) -> str:
        noun = self.engine.get_noun(noun_id)
        return f"{noun.lemma} - {noun.english_gloss}"

    def _selected_persons(self) -> list[str]:
        if self.possessive_mode != POSSESSIVE_MODE:
            return []
        return [person for person in PERSON_ORDER if self.person_vars[person].get()]

    def _ensure_at_least_one_person(self) -> None:
        if self.possessive_mode != POSSESSIVE_MODE:
            return
        if not any(var.get() for var in self.person_vars.values()):
            self.person_vars["1sg"].set(True)

    def _metadata_text(self) -> str:
        lines = [
            f"Case: {self._case_label(self.case_id)}",
            f"Number: {self._number_display_label()}",
            f"Possessive: {POSSESSIVE_MODE_LABELS.get(self.possessive_mode, self.possessive_mode)}",
        ]
        if self.possessive_mode == POSSESSIVE_MODE:
            lines.append(f"Person: {self._person_practice_label(self.active_person)}")
        return "\n".join(lines)

    def _number_display_label(self) -> str:
        if self.possessive_mode != POSSESSIVE_MODE:
            return self._number_label(self.number_mode)
        if self.number_mode == SINGULAR_MODE:
            return "Singular possessed item"
        if self.number_mode == PLURAL_MODE:
            return "Plural possessed items"
        return "Both"

    def _single_placeholder(self) -> str:
        if self.possessive_mode == POSSESSIVE_MODE:
            return "Type the Hungarian possessive form"
        if self.number_mode == PLURAL_MODE:
            return "Type the Hungarian plural form"
        return "Type the Hungarian form"

    def _singular_placeholder(self) -> str:
        return "Singular possessed answer" if self.possessive_mode == POSSESSIVE_MODE else "Singular answer"

    def _plural_placeholder(self) -> str:
        return "Plural possessed answer" if self.possessive_mode == POSSESSIVE_MODE else "Plural answer"

    def _singular_result_label(self) -> str:
        return "Singular possessed" if self.possessive_mode == POSSESSIVE_MODE else "Singular"

    def _plural_result_label(self) -> str:
        return "Plural possessed" if self.possessive_mode == POSSESSIVE_MODE else "Plural"

    def _person_practice_label(self, person: str | None) -> str:
        labels = {
            "1sg": "my / 1sg",
            "2sg": "your / 2sg",
            "3sg": "his/her/its / 3sg",
            "1pl": "our / 1pl",
            "2pl": "your plural / 2pl",
            "3pl": "their / 3pl",
        }
        return labels.get(person or "", person or "-")

    def _card_key(self, selection: NounCasePracticeSelection) -> tuple[str, str, str, str, str | None]:
        return (
            selection.noun_id,
            selection.case_id,
            selection.number_mode,
            selection.possessive_mode,
            selection.active_person,
        )
