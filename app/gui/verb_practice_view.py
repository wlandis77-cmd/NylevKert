from __future__ import annotations

import random

import customtkinter as ctk

from app.core.verb_conjugation import (
    CONJUGATED_MODE,
    DERIVED_FORM_LABELS,
    DERIVED_MODE,
    MOOD_LABELS,
    OBJECT_LABELS,
    PERSON_ORDER,
    TENSE_LABELS,
    VerbConjugationEngine,
    VerbPracticeSelection,
    option_label,
    requires_person_for_derived_form,
)
from app.core.verb_database_validation import validate_verb_database
from app.gui import theme
from app.gui.accented_input_helper import attach_accent_selector
from app.gui.components import AppCard, PrimaryButton, SecondaryButton
from app.gui.widgets import ViewFrame, swap_children


class VerbPracticeView(ViewFrame):
    def __init__(self, master):
        super().__init__(master)
        self.engine = VerbConjugationEngine()
        self.mode = CONJUGATED_MODE
        verbs = self.engine.list_verbs()
        self.verb_id = verbs[0].verb_id if verbs else ""
        self.mood = "indicative"
        self.tense = "present"
        self.object_relationship = "indefinite"
        self.person = "1sg"
        self.selected_persons: set[str] = {"1sg"}
        self.form_type = "standard_infinitive"
        self.answer = ctk.StringVar(value="")
        self.feedback = ctk.StringVar(value="")
        self.feedback_status = ctk.StringVar(value="")
        self.feedback_answer = ctk.StringVar(value="")
        self.feedback_note = ctk.StringVar(value="")
        self._verb_labels = {self._verb_label(verb.verb_id): verb.verb_id for verb in verbs}
        self._ensure_valid_selection(clear_answer=True)
        self.render()

    def render(self) -> None:
        swap_children(self, self._build_view)

    def _build_view(self) -> None:
        self.grid_rowconfigure(0, weight=1)
        scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        scroll.grid(row=0, column=0, sticky="nsew")
        scroll.grid_columnconfigure(0, weight=1)

        header = AppCard(
            scroll,
            accent=theme.SOFT_BLUE,
        )
        header.grid(row=0, column=0, sticky="ew", pady=(0, theme.PAD_MD))
        header.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            header,
            text="Verb Conjugation",
            text_color=theme.TEXT_PRIMARY,
            font=theme.font(30, "bold"),
            anchor="w",
        ).grid(row=0, column=0, sticky="ew", padx=theme.PAD_XL, pady=(theme.PAD_XL, 2))
        ctk.CTkLabel(
            header,
            text="Practice verified Hungarian verb forms from NyelvKert's local verb database.",
            text_color=theme.TEXT_SECONDARY,
            anchor="w",
            wraplength=880,
            justify="left",
        ).grid(row=1, column=0, sticky="ew", padx=theme.PAD_XL, pady=(0, theme.PAD_LG))

        controls = AppCard(scroll, title="Practice Setup")
        controls.grid(row=1, column=0, sticky="ew", pady=(0, theme.PAD_MD))
        controls.grid_columnconfigure(0, weight=1)
        row = 2
        self._mode_toggle(controls, row)
        row += 1
        self._verb_selector(controls, row)
        row += 1
        if self.mode == CONJUGATED_MODE:
            self._option_buttons(controls, row, "Mood", list(MOOD_LABELS), self.mood, self._mood_enabled, self._set_mood, "mood")
            row += 1
            self._option_buttons(controls, row, "Tense", list(TENSE_LABELS), self.tense, self._tense_enabled, self._set_tense, "tense")
            row += 1
            self._option_buttons(
                controls,
                row,
                "Object Relationship",
                list(OBJECT_LABELS),
                self.object_relationship,
                self._object_enabled,
                self._set_object_relationship,
                "object",
            )
            row += 1
            self._person_buttons(controls, row, self._person_enabled)
            row += 1
        else:
            self._option_buttons(
                controls,
                row,
                "Form Type",
                list(DERIVED_FORM_LABELS),
                self.form_type,
                self._form_type_enabled,
                self._set_form_type,
                "derived",
            )
            row += 1
            if requires_person_for_derived_form(self.form_type):
                self._person_buttons(controls, row, self._derived_person_enabled)
                row += 1

        self._practice_card(scroll, 2)
        self._validation_summary(scroll, 3)

    def _mode_toggle(self, parent, row: int) -> None:
        frame = ctk.CTkFrame(parent, fg_color="transparent")
        frame.grid(row=row, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))
        frame.grid_columnconfigure((0, 1), weight=1)
        for column, (mode, label) in enumerate(
            [(CONJUGATED_MODE, "Conjugated Forms"), (DERIVED_MODE, "Derived / Non-Finite")]
        ):
            button_cls = PrimaryButton if self.mode == mode else SecondaryButton
            button_cls(frame, label, command=lambda value=mode: self._set_mode(value)).grid(
                row=0,
                column=column,
                sticky="ew",
                padx=(0 if column == 0 else theme.PAD_SM, 0),
            )

    def _verb_selector(self, parent, row: int) -> None:
        frame = ctk.CTkFrame(parent, fg_color="transparent")
        frame.grid(row=row, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))
        frame.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(frame, text="Verb", text_color=theme.TEXT_SECONDARY, anchor="w", width=150).grid(row=0, column=0, sticky="w")
        current = self._verb_label(self.verb_id)
        selected = ctk.StringVar(value=current)

        def choose(label: str) -> None:
            self.verb_id = self._verb_labels[label]
            self._ensure_valid_selection(clear_answer=True)
            self.render()

        ctk.CTkOptionMenu(frame, values=list(self._verb_labels), variable=selected, command=choose).grid(
            row=0,
            column=1,
            sticky="ew",
        )

    def _option_buttons(
        self,
        parent,
        row: int,
        label: str,
        values: list[str],
        current: str,
        is_enabled,
        setter,
        label_kind: str,
    ) -> None:
        frame = ctk.CTkFrame(parent, fg_color="transparent")
        frame.grid(row=row, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))
        frame.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(frame, text=label, text_color=theme.TEXT_SECONDARY, anchor="w", width=150).grid(row=0, column=0, sticky="w")
        buttons = ctk.CTkFrame(frame, fg_color="transparent")
        buttons.grid(row=0, column=1, sticky="ew")
        for column, value in enumerate(values):
            enabled = is_enabled(value)
            selected = value == current
            buttons.grid_columnconfigure(column, weight=1)
            button = ctk.CTkButton(
                buttons,
                text=option_label(label_kind, value),
                command=(lambda v=value: setter(v)) if enabled else None,
                state="normal" if enabled else "disabled",
                height=34,
                corner_radius=theme.RADIUS_MD,
                fg_color=theme.PRIMARY if selected and enabled else theme.SOFT_PURPLE if enabled else theme.SOFT_GRAY,
                hover_color=theme.PRIMARY_HOVER if selected else theme.BORDER,
                text_color=theme.TEXT_ON_PRIMARY if selected and enabled else theme.PRIMARY if enabled else theme.LOCKED_TEXT,
                font=theme.font(theme.FONT_SMALL, "bold"),
            )
            button.grid(row=0, column=column, sticky="ew", padx=(0 if column == 0 else 4, 0))

    def _person_buttons(self, parent, row: int, is_enabled) -> None:
        frame = ctk.CTkFrame(parent, fg_color="transparent")
        frame.grid(row=row, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))
        frame.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(frame, text="Person / Pronoun", text_color=theme.TEXT_SECONDARY, anchor="w", width=150).grid(
            row=0,
            column=0,
            sticky="w",
        )
        buttons = ctk.CTkFrame(frame, fg_color="transparent")
        buttons.grid(row=0, column=1, sticky="ew")
        for column, person in enumerate(PERSON_ORDER):
            enabled = is_enabled(person)
            selected = person in self.selected_persons and enabled
            active_card_person = person == self.person and selected
            buttons.grid_columnconfigure(column, weight=1)
            button = ctk.CTkButton(
                buttons,
                text=option_label("person", person),
                command=(lambda p=person: self._toggle_person(p)) if enabled else None,
                state="normal" if enabled else "disabled",
                height=34,
                corner_radius=theme.RADIUS_MD,
                fg_color=theme.PRIMARY if active_card_person else theme.SECONDARY if selected else theme.SOFT_PURPLE if enabled else theme.SOFT_GRAY,
                hover_color=theme.PRIMARY_HOVER if selected else theme.BORDER,
                text_color=theme.TEXT_ON_PRIMARY if selected else theme.PRIMARY if enabled else theme.LOCKED_TEXT,
                font=theme.font(theme.FONT_SMALL, "bold"),
            )
            button.grid(row=0, column=column, sticky="ew", padx=(0 if column == 0 else 4, 0))

    def _practice_card(self, parent, row: int) -> None:
        verb = self.engine.get_verb(self.verb_id)
        selection = self._selection()
        slot = self.engine.get_correct_form(selection)
        card = AppCard(parent, title="Practice Card")
        card.grid(row=row, column=0, sticky="ew", pady=(0, theme.PAD_MD))
        card.grid_columnconfigure(0, weight=3)
        card.grid_columnconfigure(1, weight=2)
        ctk.CTkLabel(
            card,
            text=f"{verb.lemma} ({verb.infinitive})",
            text_color=theme.TEXT_PRIMARY,
            font=theme.font(theme.FONT_HEADING, "bold"),
            anchor="w",
        ).grid(row=2, column=0, sticky="ew", padx=(theme.PAD_LG, theme.PAD_SM), pady=(0, 2))
        ctk.CTkLabel(
            card,
            text=verb.english_gloss,
            text_color=theme.TEXT_SECONDARY,
            anchor="w",
        ).grid(row=3, column=0, sticky="ew", padx=(theme.PAD_LG, theme.PAD_SM), pady=(0, theme.PAD_SM))
        ctk.CTkLabel(
            card,
            text=self._selection_summary(selection),
            text_color=theme.MUTED,
            font=theme.font(theme.FONT_SMALL, "bold"),
            anchor="w",
            wraplength=640,
            justify="left",
        ).grid(row=4, column=0, sticky="ew", padx=(theme.PAD_LG, theme.PAD_SM), pady=(0, theme.PAD_MD))
        self._answer_panel(card, row=2, rowspan=7)

        if slot is None:
            ctk.CTkLabel(
                card,
                text="No verified form is available for this combination.",
                text_color=theme.WARNING,
                anchor="w",
                wraplength=640,
                justify="left",
            ).grid(row=5, column=0, sticky="ew", padx=(theme.PAD_LG, theme.PAD_SM), pady=(0, theme.PAD_LG))
            return

        entry = ctk.CTkEntry(card, textvariable=self.answer, placeholder_text="Type the Hungarian form")
        entry.grid(row=5, column=0, sticky="ew", padx=(theme.PAD_LG, theme.PAD_SM), pady=(0, theme.PAD_SM))
        attach_accent_selector(card, entry, 6, padx=(theme.PAD_LG, theme.PAD_SM))
        actions = ctk.CTkFrame(card, fg_color="transparent")
        actions.grid(row=7, column=0, sticky="ew", padx=(theme.PAD_LG, theme.PAD_SM), pady=(0, theme.PAD_LG))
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
            font=theme.font(30, "bold"),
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
        report = validate_verb_database(self.engine.database.path)
        text = (
            f"Local verb database: {report.verb_count} verbs, schema {report.schema_version}. "
            f"{'Validation passed.' if report.ok else 'Validation needs attention.'}"
        )
        ctk.CTkLabel(parent, text=text, text_color=theme.MUTED, anchor="w").grid(row=row, column=0, sticky="ew")

    def _selection(self) -> VerbPracticeSelection:
        return VerbPracticeSelection(
            verb_id=self.verb_id,
            mode=self.mode,
            mood=self.mood,
            tense=self.tense,
            object_relationship=self.object_relationship,
            person=self.person,
            form_type=self.form_type,
        )

    def _selection_summary(self, selection: VerbPracticeSelection) -> str:
        if selection.mode == DERIVED_MODE:
            parts = [option_label("derived", selection.form_type or "")]
            if selection.person:
                parts.append(option_label("person", selection.person))
            return " - ".join(part for part in parts if part)
        return " - ".join(
            [
                option_label("mood", selection.mood or ""),
                option_label("tense", selection.tense or ""),
                option_label("object", selection.object_relationship or ""),
                option_label("person", selection.person or ""),
            ]
        )

    def _set_mode(self, mode: str) -> None:
        self.mode = mode
        self._ensure_valid_selection(clear_answer=True)
        self.render()

    def _set_mood(self, mood: str) -> None:
        self.mood = mood
        self._ensure_valid_selection(clear_answer=True)
        self.render()

    def _set_tense(self, tense: str) -> None:
        self.tense = tense
        self._ensure_valid_selection(clear_answer=True)
        self.render()

    def _set_object_relationship(self, relationship: str) -> None:
        self.object_relationship = relationship
        self._ensure_valid_selection(clear_answer=True)
        self.render()

    def _set_form_type(self, form_type: str) -> None:
        self.form_type = form_type
        self._ensure_valid_selection(clear_answer=True)
        self.render()

    def _ensure_valid_selection(self, *, clear_answer: bool = False) -> None:
        if not self.selected_persons:
            self.selected_persons = {self.person or "1sg"}
        if self.mode == CONJUGATED_MODE:
            valid_moods = self.engine.get_valid_moods(self.verb_id)
            if self.mood not in valid_moods and valid_moods:
                self.mood = valid_moods[0]
            valid_tenses = self.engine.get_valid_tenses(self.verb_id, self.mood)
            if self.tense not in valid_tenses and valid_tenses:
                self.tense = valid_tenses[0]
            valid_objects = self.engine.get_valid_object_relationships(self.verb_id, self.mood, self.tense)
            if self.object_relationship not in valid_objects and valid_objects:
                self.object_relationship = valid_objects[0]
            valid_persons = self.engine.get_valid_persons(
                self.verb_id,
                CONJUGATED_MODE,
                mood=self.mood,
                tense=self.tense,
                object_relationship=self.object_relationship,
            )
            self._choose_current_person(valid_persons)
        else:
            valid_types = self.engine.get_derived_form_types(self.verb_id)
            if self.form_type not in valid_types and valid_types:
                self.form_type = valid_types[0]
            valid_persons = self.engine.get_valid_persons(self.verb_id, DERIVED_MODE, form_type=self.form_type)
            self._choose_current_person(valid_persons)
        if clear_answer:
            self.answer.set("")
            self._clear_feedback()

    def _choose_current_person(self, valid_persons: list[str]) -> None:
        if not valid_persons:
            return
        selected_valid = [person for person in PERSON_ORDER if person in self.selected_persons and person in valid_persons]
        if self.person not in selected_valid:
            self.person = selected_valid[0] if selected_valid else next(iter(self.selected_persons))

    def _toggle_person(self, person: str) -> None:
        enabled = self._derived_person_enabled(person) if self.mode == DERIVED_MODE else self._person_enabled(person)
        if not enabled:
            return
        if person in self.selected_persons:
            valid_selected = self._valid_selected_persons()
            if len(valid_selected) <= 1 and person in valid_selected:
                return
            self.selected_persons.remove(person)
        else:
            self.selected_persons.add(person)
            self.person = person
        valid_selected = self._valid_selected_persons()
        if self.person not in valid_selected and valid_selected:
            self.person = valid_selected[0]
        self._ensure_valid_selection(clear_answer=True)
        self.render()

    def _mood_enabled(self, value: str) -> bool:
        return value in self.engine.get_valid_moods(self.verb_id)

    def _tense_enabled(self, value: str) -> bool:
        return value in self.engine.get_valid_tenses(self.verb_id, self.mood)

    def _object_enabled(self, value: str) -> bool:
        return value in self.engine.get_valid_object_relationships(self.verb_id, self.mood, self.tense)

    def _person_enabled(self, value: str) -> bool:
        return value in self.engine.get_valid_persons(
            self.verb_id,
            CONJUGATED_MODE,
            mood=self.mood,
            tense=self.tense,
            object_relationship=self.object_relationship,
        )

    def _form_type_enabled(self, value: str) -> bool:
        return value in self.engine.get_derived_form_types(self.verb_id)

    def _derived_person_enabled(self, value: str) -> bool:
        return value in self.engine.get_valid_persons(self.verb_id, DERIVED_MODE, form_type=self.form_type)

    def _clear_feedback(self) -> None:
        self.feedback.set("")
        self.feedback_status.set("")
        self.feedback_answer.set("")
        self.feedback_note.set("")

    def _set_feedback(self, status: str, answer: str = "", note: str = "") -> None:
        parts = [status]
        if answer:
            parts.append(f"Correct form: {answer}")
        if note:
            parts.append(note)
        self.feedback.set("\n".join(parts))
        self.feedback_status.set(status)
        self.feedback_answer.set(answer)
        self.feedback_note.set(note)

    def _check(self) -> None:
        slot = self.engine.get_correct_form(self._selection())
        result = self.engine.grade_answer(self.answer.get(), slot)
        if not result.correct_form:
            self._set_feedback("No verified form is available for this combination.")
            return
        prefix = "Correct." if result.correct else "Not quite."
        self._set_feedback(prefix, result.correct_form, result.verification_note or "")

    def _next_card(self) -> None:
        selection = self._next_selection()
        if selection is None:
            self.answer.set("")
            self._set_feedback("No verified form is available for the selected pronouns and current options.")
            return
        self.verb_id = selection.verb_id
        self.mode = selection.mode
        self.mood = selection.mood or self.mood
        self.tense = selection.tense or self.tense
        self.object_relationship = selection.object_relationship or self.object_relationship
        self.person = selection.person or self.person
        self.form_type = selection.form_type or self.form_type
        self._ensure_valid_selection(clear_answer=True)
        self.render()

    def _next_selection(self) -> VerbPracticeSelection | None:
        people = [person for person in PERSON_ORDER if person in self.selected_persons]
        candidates: list[VerbPracticeSelection] = []
        for verb in self.engine.list_verbs():
            if self.mode == DERIVED_MODE:
                if requires_person_for_derived_form(self.form_type):
                    for person in people:
                        selection = VerbPracticeSelection(
                            verb_id=verb.verb_id,
                            mode=DERIVED_MODE,
                            form_type=self.form_type,
                            person=person,
                        )
                        if self.engine.is_selection_valid(selection):
                            candidates.append(selection)
                else:
                    selection = VerbPracticeSelection(
                        verb_id=verb.verb_id,
                        mode=DERIVED_MODE,
                        form_type=self.form_type,
                    )
                    if self.engine.is_selection_valid(selection):
                        candidates.append(selection)
                continue
            for person in people:
                selection = VerbPracticeSelection(
                    verb_id=verb.verb_id,
                    mode=CONJUGATED_MODE,
                    mood=self.mood,
                    tense=self.tense,
                    object_relationship=self.object_relationship,
                    person=person,
                )
                if self.engine.is_selection_valid(selection):
                    candidates.append(selection)
        alternatives = [
            selection
            for selection in candidates
            if selection.verb_id != self.verb_id or (selection.person and selection.person != self.person)
        ]
        return random.choice(alternatives or candidates) if candidates else None

    def _valid_selected_persons(self) -> list[str]:
        if self.mode == DERIVED_MODE:
            valid = self.engine.get_valid_persons(self.verb_id, DERIVED_MODE, form_type=self.form_type)
        else:
            valid = self.engine.get_valid_persons(
                self.verb_id,
                CONJUGATED_MODE,
                mood=self.mood,
                tense=self.tense,
                object_relationship=self.object_relationship,
            )
        return [person for person in PERSON_ORDER if person in self.selected_persons and person in valid]

    def _verb_label(self, verb_id: str) -> str:
        verb = self.engine.get_verb(verb_id)
        return f"{verb.lemma} - {verb.english_gloss}"
