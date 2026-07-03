from __future__ import annotations

import json
from tkinter import messagebox

import customtkinter as ctk

from app.core.progress_service import ProgressService
from app.core.srs import (
    DEFAULT_DECK_ID,
    RATING_AGAIN,
    RATING_GOOD,
    RATING_HARD,
    StudySessionQueueManager,
    parse_card_batch,
    srs_card_audio_text,
)
from app.gui import theme
from app.gui.accented_input_helper import attach_accent_selector
from app.gui.background_tasks import run_background_task
from app.gui.components import AppCard, DangerButton, PillBadge, PrimaryButton, SecondaryButton, StatCard
from app.gui.widgets import ViewFrame, swap_children


class ReviewView(ViewFrame):
    def __init__(self, master, app, progress: ProgressService):
        super().__init__(master)
        self.app = app
        self.progress = progress
        self.srs = progress.srs
        self.mode = "review"
        self.current_card: dict | None = None
        self.session: StudySessionQueueManager | None = None
        self.session_active = False
        self.answer_checked = False
        self.answer_var = ctk.StringVar(value="")
        self.body: ctk.CTkFrame | None = None
        self.status = ctk.StringVar(value="")
        self.render()

    def render(self) -> None:
        swap_children(self, self._build_view)

    def _build_view(self) -> None:
        self.grid_rowconfigure(3, weight=1)
        ctk.CTkLabel(
            self,
            text="Vocabulary Review",
            text_color=theme.TEXT_PRIMARY,
            font=theme.font(30, "bold"),
            anchor="w",
        ).grid(row=0, column=0, sticky="ew", padx=theme.PAD_LG, pady=(theme.PAD_LG, 2))
        ctk.CTkLabel(
            self,
            text="Study due, new, and learning cards with spaced repetition.",
            text_color=theme.TEXT_SECONDARY,
            anchor="w",
        ).grid(row=1, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))

        nav = ctk.CTkFrame(self, fg_color="transparent")
        nav.grid(row=2, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))
        nav.grid_columnconfigure(tuple(range(6)), weight=1)
        for column, (key, label) in enumerate(
            [
                ("review", "Study Cards"),
                ("browser", "Card Browser"),
                ("stats", "Stats"),
                ("options", "Deck Options"),
                ("manual", "Add Card"),
                ("import", "Import Cards"),
            ]
        ):
            button_cls = PrimaryButton if key == self.mode else SecondaryButton
            button_cls(nav, label, command=lambda value=key: self._switch(value)).grid(
                row=0,
                column=column,
                sticky="ew",
                padx=(0 if column == 0 else theme.PAD_SM, 0),
            )

        self.body = ctk.CTkFrame(self, fg_color="transparent")
        self.body.grid(row=3, column=0, sticky="nsew", padx=theme.PAD_LG, pady=(0, theme.PAD_LG))
        self.body.grid_columnconfigure(0, weight=1)
        self.body.grid_rowconfigure(0, weight=1)
        self._render_body()

    def _switch(self, mode: str) -> None:
        self.mode = mode
        self.answer_checked = False
        self.answer_var.set("")
        self.status.set("")
        self.render()

    def _render_body(self) -> None:
        if self.body is None:
            return
        swap_children(self.body, self._build_body)

    def _build_body(self) -> None:
        if self.mode == "browser":
            self._render_browser(self.body)
        elif self.mode == "stats":
            self._render_stats(self.body)
        elif self.mode == "options":
            self._render_options(self.body)
        elif self.mode == "manual":
            self._render_manual(self.body)
        elif self.mode == "import":
            self._render_import(self.body)
        else:
            self._render_review(self.body)

    def _render_review(self, parent) -> None:
        stats = self.srs.get_stats()
        session_stats = self._session_stats()
        top = ctk.CTkFrame(parent, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew")
        top.grid_columnconfigure(tuple(range(5)), weight=1)
        stat_cards = [
            ("New remaining", session_stats["new_remaining"], theme.SOFT_BLUE),
            ("Review remaining", session_stats["review_remaining"], theme.SOFT_MINT),
            ("Learning due", session_stats["learning_due"], theme.SOFT_PURPLE),
            ("Learning waiting", session_stats["learning_waiting"], theme.SOFT_PEACH),
            ("Completed", session_stats["completed_this_session"], theme.SOFT_PINK),
        ]
        for column, (label, value, color) in enumerate(stat_cards):
            StatCard(top, label, str(value), color).grid(
                row=0,
                column=column,
                sticky="nsew",
                padx=(0 if column == 0 else theme.PAD_SM, 0),
                pady=theme.PAD_SM,
            )

        if not self.session_active:
            self._render_session_start(parent, stats, session_stats)
            return

        if self.session is None:
            self.session = self.srs.create_study_session(DEFAULT_DECK_ID)
        if self.current_card is None:
            self.current_card = self.session.get_next_card()
        card = self.current_card
        review_card = AppCard(parent, accent=theme.CARD_BG)
        review_card.grid(row=1, column=0, sticky="nsew", pady=theme.PAD_MD)
        review_card.grid_columnconfigure(0, weight=3)
        review_card.grid_columnconfigure(1, weight=2)
        if not card:
            self.session_active = False
            review_card.grid_columnconfigure(1, weight=0)
            ctk.CTkLabel(
                review_card,
                text="Session complete",
                text_color=theme.TEXT_PRIMARY,
                font=theme.font(theme.FONT_HEADING, "bold"),
                anchor="w",
            ).grid(row=0, column=0, sticky="ew", padx=theme.PAD_XL, pady=(theme.PAD_XL, 4))
            next_due = stats.get("next_due_at") or "No future review scheduled yet."
            ctk.CTkLabel(
                review_card,
                text=f"Cards studied today: {stats['cards_studied_today']}   Graduated today: {stats['cards_graduated_today']}   Next due: {next_due}",
                text_color=theme.TEXT_SECONDARY,
                wraplength=860,
                justify="left",
                anchor="w",
            ).grid(row=1, column=0, sticky="ew", padx=theme.PAD_XL, pady=(0, theme.PAD_LG))
            actions = ctk.CTkFrame(review_card, fg_color="transparent")
            actions.grid(row=2, column=0, sticky="ew", padx=theme.PAD_XL, pady=(0, theme.PAD_XL))
            actions.grid_columnconfigure((0, 1), weight=1)
            PrimaryButton(actions, "Start Session", command=self._start_session).grid(row=0, column=0, sticky="ew", padx=(0, theme.PAD_SM))
            SecondaryButton(actions, "Deck Options", command=lambda: self._switch("options")).grid(row=0, column=1, sticky="ew", padx=(theme.PAD_SM, 0))
            return

        PillBadge(review_card, str(card["queue_state"]).upper(), "ready" if card["queue_state"] == "new" else "due").grid(
            row=0, column=0, sticky="w", padx=(theme.PAD_XL, theme.PAD_SM), pady=(theme.PAD_XL, theme.PAD_SM)
        )
        ctk.CTkLabel(
            review_card,
            text=self._direction_label(card),
            text_color=theme.MUTED,
            font=theme.font(theme.FONT_SMALL, "bold"),
            anchor="w",
        ).grid(row=1, column=0, sticky="ew", padx=(theme.PAD_XL, theme.PAD_SM), pady=(0, 2))
        ctk.CTkLabel(
            review_card,
            text=self._prompt_text(card),
            text_color=theme.TEXT_PRIMARY,
            font=theme.font(34, "bold"),
            wraplength=640,
            justify="left",
            anchor="w",
        ).grid(row=2, column=0, sticky="ew", padx=(theme.PAD_XL, theme.PAD_SM), pady=(0, theme.PAD_SM))
        ctk.CTkLabel(
            review_card,
            text=f"{card.get('deck_name', 'Deck')} - {card.get('card_type', 'card').replace('_', ' ').title()}",
            text_color=theme.MUTED,
            font=theme.font(theme.FONT_SMALL, "bold"),
            anchor="w",
        ).grid(row=3, column=0, sticky="ew", padx=(theme.PAD_XL, theme.PAD_SM), pady=(0, theme.PAD_MD))
        self._answer_panel(review_card, card)

        ctk.CTkLabel(review_card, text="Your answer", text_color=theme.TEXT_SECONDARY, anchor="w").grid(
            row=4, column=0, sticky="ew", padx=(theme.PAD_XL, theme.PAD_SM), pady=(0, 4)
        )
        answer_entry = ctk.CTkEntry(review_card, textvariable=self.answer_var)
        answer_entry.grid(row=5, column=0, sticky="ew", padx=(theme.PAD_XL, theme.PAD_SM), pady=(0, theme.PAD_SM))
        answer_entry.bind("<Return>", lambda _event: self._check_answer())
        attach_accent_selector(review_card, answer_entry, 6, padx=(theme.PAD_XL, theme.PAD_SM))

        if not self.answer_checked:
            PrimaryButton(review_card, "Reveal Answer", command=self._check_answer).grid(
                row=7,
                column=0,
                sticky="ew",
                padx=(theme.PAD_XL, theme.PAD_SM),
                pady=(0, theme.PAD_XL),
            )
        else:
            audio = ctk.CTkFrame(review_card, fg_color="transparent")
            audio.grid(row=7, column=0, sticky="ew", padx=(theme.PAD_XL, theme.PAD_SM), pady=(0, theme.PAD_SM))
            audio.grid_columnconfigure(0, weight=1)
            SecondaryButton(audio, "Play Hungarian Audio", command=lambda: self._play_answer_audio(card)).grid(row=0, column=0, sticky="ew")
            grades = ctk.CTkFrame(review_card, fg_color="transparent")
            grades.grid(row=8, column=0, sticky="ew", padx=(theme.PAD_XL, theme.PAD_SM), pady=(0, theme.PAD_XL))
            grades.grid_columnconfigure((0, 1, 2), weight=1)
            SecondaryButton(grades, RATING_AGAIN, command=lambda: self._grade(RATING_AGAIN)).grid(row=0, column=0, sticky="ew", padx=(0, theme.PAD_SM))
            SecondaryButton(grades, RATING_HARD, command=lambda: self._grade(RATING_HARD)).grid(row=0, column=1, sticky="ew", padx=theme.PAD_SM)
            PrimaryButton(grades, RATING_GOOD, command=lambda: self._grade(RATING_GOOD)).grid(row=0, column=2, sticky="ew", padx=(theme.PAD_SM, 0))

        ctk.CTkLabel(parent, textvariable=self.status, text_color=theme.TEXT_SECONDARY, anchor="w").grid(
            row=2,
            column=0,
            sticky="ew",
            pady=(0, theme.PAD_SM),
        )

    def _answer_panel(self, parent, card: dict) -> None:
        panel = ctk.CTkFrame(parent, fg_color=theme.SOFT_GRAY, corner_radius=theme.RADIUS_LG)
        panel.grid(
            row=0,
            column=1,
            rowspan=9,
            sticky="nsew",
            padx=(theme.PAD_MD, theme.PAD_XL),
            pady=(theme.PAD_XL, theme.PAD_XL),
        )
        panel.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            panel,
            text="Answer",
            text_color=theme.MUTED,
            font=theme.font(theme.FONT_SMALL, "bold"),
            anchor="w",
        ).grid(row=0, column=0, sticky="ew", padx=theme.PAD_LG, pady=(theme.PAD_LG, theme.PAD_SM))

        if not self.answer_checked:
            return

        ctk.CTkLabel(
            panel,
            text="Answer revealed",
            text_color=theme.TEXT_SECONDARY,
            font=theme.font(theme.FONT_BODY_LARGE, "bold"),
            anchor="w",
        ).grid(row=1, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_XS))
        ctk.CTkLabel(
            panel,
            text=self._answer_text(card),
            text_color=theme.PRIMARY,
            font=theme.font(30, "bold"),
            wraplength=520,
            justify="left",
            anchor="w",
        ).grid(row=2, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))
        example = card.get("example_hungarian") or ""
        if example:
            ctk.CTkLabel(
                panel,
                text=example,
                text_color=theme.TEXT_SECONDARY,
                wraplength=520,
                justify="left",
                anchor="w",
            ).grid(row=3, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_LG))

    def _render_session_start(self, parent, stats: dict, session_stats: dict) -> None:
        card = AppCard(parent, accent=theme.CARD_BG)
        card.grid(row=1, column=0, sticky="nsew", pady=theme.PAD_MD)
        card.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            card,
            text="Ready for a study session",
            text_color=theme.TEXT_PRIMARY,
            font=theme.font(theme.FONT_HEADING, "bold"),
            anchor="w",
        ).grid(row=0, column=0, sticky="ew", padx=theme.PAD_XL, pady=(theme.PAD_XL, 4))
        ctk.CTkLabel(
            card,
            text=(
                f"Due today: {stats['due_today']}   New available: {stats['new_available_today']}   "
                f"Learning waiting: {session_stats['learning_waiting']}"
            ),
            text_color=theme.TEXT_SECONDARY,
            wraplength=860,
            justify="left",
            anchor="w",
        ).grid(row=1, column=0, sticky="ew", padx=theme.PAD_XL, pady=(0, theme.PAD_LG))
        PrimaryButton(card, "Continue Session" if self.session else "Start Session", command=self._start_session).grid(
            row=2,
            column=0,
            sticky="ew",
            padx=theme.PAD_XL,
            pady=(0, theme.PAD_XL),
        )

    def _start_session(self) -> None:
        if self.session is None:
            self.session = self.srs.create_study_session(DEFAULT_DECK_ID)
        self.session_active = True
        self.current_card = self.session.get_next_card()
        self._reset_answer_state()
        self._render_body()

    def _check_answer(self) -> None:
        if not self.current_card:
            return
        if self.session is None:
            self.session = self.srs.create_study_session(DEFAULT_DECK_ID)
        self.answer_checked = True
        self._render_body()

    def _grade(self, rating: str) -> None:
        if not self.current_card or not self.answer_checked:
            return
        if self.session is None:
            self.session = self.srs.create_study_session(DEFAULT_DECK_ID)
        state = self.session.answer_card(
            str(self.current_card["id"]),
            rating,
            typed_answer=self.answer_var.get(),
        )
        due = state.due_at.isoformat() if state.due_at else "later"
        self.status.set(f"{rating}: next due {due}.")
        self.current_card = self.session.get_next_card()
        if self.current_card is None:
            self.session_active = False
        self._reset_answer_state()
        self._render_body()

    def _reset_answer_state(self) -> None:
        self.answer_var.set("")
        self.answer_checked = False

    def _session_stats(self) -> dict:
        if self.session is not None:
            return self.session.get_stats()
        return self.srs.get_session_stats(DEFAULT_DECK_ID)

    def _prompt_text(self, card: dict) -> str:
        return str(card.get("front") or card.get("back") or "")

    def _answer_text(self, card: dict) -> str:
        return str(card.get("back") or card.get("front") or "")

    def _direction_label(self, card: dict) -> str:
        front_language = str(card.get("front_language") or "").strip()
        back_language = str(card.get("back_language") or "").strip()
        if front_language and back_language:
            return f"Front: {front_language} -> {back_language}"
        return "Front"

    def _audio_text(self, card: dict) -> str:
        return srs_card_audio_text(card)

    def _play_answer_audio(self, card: dict) -> None:
        text = self._audio_text(card).strip()
        if not text:
            return
        self.app.play_text_async(text, f"srs_answer_{card['id']}", on_status=self.status.set)

    def _render_stats(self, parent) -> None:
        scroll = ctk.CTkScrollableFrame(parent, fg_color="transparent")
        scroll.grid(row=0, column=0, sticky="nsew")
        scroll.grid_columnconfigure((0, 1, 2, 3), weight=1)
        stats = self.srs.get_stats()
        cards = [
            ("Due Today", stats["due_today"], theme.SOFT_PINK),
            ("New Available", stats["new_available_today"], theme.SOFT_BLUE),
            ("Learning", stats["learning_cards"], theme.SOFT_PURPLE),
            ("Relearning", stats["relearning_cards"], theme.SOFT_PEACH),
            ("Review", stats["review_cards"], theme.SOFT_MINT),
            ("Mature", stats["mature_cards"], theme.SOFT_MINT),
            ("Suspended", stats["suspended_cards"], theme.SOFT_GRAY),
            ("Total", stats["total_cards"], theme.SOFT_BLUE),
            ("Lapses", stats["lapses"], theme.SOFT_PEACH),
            ("Retention", f"{stats['retention'] * 100:.0f}%", theme.SOFT_MINT),
            ("Cards Studied Today", stats["cards_studied_today"], theme.SOFT_PURPLE),
            ("Graduated Today", stats["cards_graduated_today"], theme.SOFT_BLUE),
            ("Review Logs Today", stats["reviews_today"], theme.SOFT_PURPLE),
            ("Last 7 Days", stats["reviews_last_7_days"], theme.SOFT_BLUE),
            ("Unit Cards", stats["cards_added_from_completed_units"], theme.SOFT_MINT),
            ("Manual Cards", stats["cards_added_manually"], theme.SOFT_PEACH),
        ]
        for index, (label, value, color) in enumerate(cards):
            StatCard(scroll, label, str(value), color).grid(
                row=index // 4,
                column=index % 4,
                sticky="nsew",
                padx=theme.PAD_SM,
                pady=theme.PAD_SM,
            )

    def _render_options(self, parent) -> None:
        options = self.srs.get_deck_options(DEFAULT_DECK_ID)
        card = AppCard(parent, title="Deck Options", subtitle="Simple scheduling controls for the Hungarian Vocabulary deck.")
        card.grid(row=0, column=0, sticky="ew", pady=theme.PAD_SM)
        card.grid_columnconfigure(1, weight=1)
        new_limit = ctk.StringVar(value=str(options.new_cards_per_day))
        review_limit = ctk.StringVar(value=str(options.max_reviews_per_day))
        retention = ctk.StringVar(value=f"{options.retention_target:.2f}")
        steps = ctk.StringVar(value=", ".join(str(step) for step in options.learning_steps_minutes))
        relearning_steps = ctk.StringVar(value=", ".join(str(step) for step in options.relearning_steps_minutes))
        learn_ahead = ctk.StringVar(value=str(options.learn_ahead_limit_minutes))
        graduating = ctk.StringVar(value=str(options.graduating_interval_days))
        good_interval = ctk.StringVar(value=str(options.easy_interval_days))
        max_interval = ctk.StringVar(value=str(options.max_interval_days))
        rows = [
            ("New cards per day", new_limit),
            ("Max reviews per day", review_limit),
            ("Retention target", retention),
            ("Learning steps (minutes)", steps),
            ("Relearning steps (minutes)", relearning_steps),
            ("Learn ahead limit (minutes)", learn_ahead),
            ("Graduating interval (days)", graduating),
            ("Good interval (days)", good_interval),
            ("Max interval (days)", max_interval),
        ]
        for index, (label, var) in enumerate(rows, start=2):
            ctk.CTkLabel(card, text=label, text_color=theme.TEXT_SECONDARY, anchor="w").grid(
                row=index,
                column=0,
                sticky="w",
                padx=theme.PAD_LG,
                pady=(0, theme.PAD_SM),
            )
            ctk.CTkEntry(card, textvariable=var).grid(row=index, column=1, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))

        message = ctk.StringVar(value="")

        def save() -> None:
            updated = self.srs.update_deck_options(
                DEFAULT_DECK_ID,
                new_cards_per_day=new_limit.get(),
                max_reviews_per_day=review_limit.get(),
                retention_target=retention.get(),
                learning_steps_minutes=steps.get(),
                relearning_steps_minutes=relearning_steps.get(),
                learn_ahead_limit_minutes=learn_ahead.get(),
                graduating_interval_days=graduating.get(),
                easy_interval_days=good_interval.get(),
                max_interval_days=max_interval.get(),
            )
            message.set(
                "Saved: "
                f"{updated.new_cards_per_day} new/day, "
                f"{updated.max_reviews_per_day} reviews/day, "
                f"learn ahead {updated.learn_ahead_limit_minutes}m."
            )

        PrimaryButton(card, "Save Deck Options", command=save).grid(
            row=2 + len(rows),
            column=0,
            columnspan=2,
            sticky="ew",
            padx=theme.PAD_LG,
            pady=(theme.PAD_SM, theme.PAD_SM),
        )
        ctk.CTkLabel(card, textvariable=message, text_color=theme.SUCCESS, anchor="w").grid(
            row=3 + len(rows),
            column=0,
            columnspan=2,
            sticky="ew",
            padx=theme.PAD_LG,
            pady=(0, theme.PAD_LG),
        )

    def _render_manual(self, parent) -> None:
        card = AppCard(parent, title="Add Manual Card", subtitle="Create a single prompt and answer card.")
        card.grid(row=0, column=0, sticky="ew", pady=theme.PAD_SM)
        card.grid_columnconfigure(1, weight=1)
        decks = self.srs.get_decks()
        deck_labels = [deck["name"] for deck in decks]
        deck_by_label = {deck["name"]: deck["id"] for deck in decks}
        deck = ctk.StringVar(value=deck_labels[0] if deck_labels else "Hungarian Vocabulary")
        front = ctk.StringVar(value="")
        back = ctk.StringVar(value="")
        accepted = ctk.StringVar(value="")
        front_language = ctk.StringVar(value="")
        back_language = ctk.StringVar(value="")
        tags = ctk.StringVar(value="")
        example_hu = ctk.StringVar(value="")
        example_en = ctk.StringVar(value="")
        fields = [
            ("Deck", deck, "menu"),
            ("Front", front, "entry"),
            ("Back", back, "entry"),
            ("Accepted variants", accepted, "entry"),
            ("Front language", front_language, "entry"),
            ("Back language", back_language, "entry"),
            ("Tags", tags, "entry"),
            ("Example Hungarian", example_hu, "entry"),
            ("Example English", example_en, "entry"),
        ]
        for index, (label, var, kind) in enumerate(fields, start=2):
            ctk.CTkLabel(card, text=label, text_color=theme.TEXT_SECONDARY, anchor="w").grid(
                row=index,
                column=0,
                sticky="w",
                padx=theme.PAD_LG,
                pady=(0, theme.PAD_SM),
            )
            if kind == "menu":
                ctk.CTkOptionMenu(card, values=deck_labels or ["Hungarian Vocabulary"], variable=var).grid(
                    row=index,
                    column=1,
                    sticky="ew",
                    padx=theme.PAD_LG,
                    pady=(0, theme.PAD_SM),
                )
            else:
                ctk.CTkEntry(card, textvariable=var).grid(row=index, column=1, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))
        message = ctk.StringVar(value="")

        def save() -> None:
            try:
                self.srs.add_manual_card(
                    deck_id=deck_by_label.get(deck.get(), DEFAULT_DECK_ID),
                    front=front.get(),
                    back=back.get(),
                    tags=tags.get(),
                    example_hungarian=example_hu.get(),
                    example_english=example_en.get(),
                    accepted_answers=accepted.get(),
                    front_language=front_language.get(),
                    back_language=back_language.get(),
                )
            except ValueError as exc:
                message.set(str(exc))
                return
            front.set("")
            back.set("")
            accepted.set("")
            front_language.set("")
            back_language.set("")
            tags.set("")
            example_hu.set("")
            example_en.set("")
            message.set("Card saved.")

        PrimaryButton(card, "Save Card", command=save).grid(
            row=2 + len(fields),
            column=0,
            columnspan=2,
            sticky="ew",
            padx=theme.PAD_LG,
            pady=(theme.PAD_SM, theme.PAD_SM),
        )
        ctk.CTkLabel(card, textvariable=message, text_color=theme.SUCCESS, anchor="w").grid(
            row=3 + len(fields),
            column=0,
            columnspan=2,
            sticky="ew",
            padx=theme.PAD_LG,
            pady=(0, theme.PAD_LG),
        )

    def _render_import(self, parent) -> None:
        scroll = ctk.CTkScrollableFrame(parent, fg_color="transparent")
        scroll.grid(row=0, column=0, sticky="nsew")
        scroll.grid_columnconfigure(0, weight=1)

        card = AppCard(
            scroll,
            title="Import Cards",
            subtitle="Paste a batch of cards to add them to the SRS deck all at once.",
        )
        card.grid(row=0, column=0, sticky="ew", pady=theme.PAD_SM)
        card.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            card,
            text=(
                "Put one card per line. Separate the front (prompt) from the back (answer) with a dash.\n"
                "You can also separate cards with commas.\n\n"
                "Example:\n"
                "dog - kutya\n"
                "thank you - köszönöm\n"
                "house - ház, water - víz"
            ),
            text_color=theme.TEXT_SECONDARY,
            anchor="w",
            justify="left",
            wraplength=820,
        ).grid(row=2, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))

        decks = self.srs.get_decks()
        deck_labels = [deck["name"] for deck in decks]
        deck_by_label = {deck["name"]: deck["id"] for deck in decks}
        deck = ctk.StringVar(value=deck_labels[0] if deck_labels else "Hungarian Vocabulary")
        deck_row = ctk.CTkFrame(card, fg_color="transparent")
        deck_row.grid(row=3, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))
        deck_row.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(deck_row, text="Deck", text_color=theme.TEXT_SECONDARY, anchor="w").grid(
            row=0, column=0, sticky="w", padx=(0, theme.PAD_MD)
        )
        ctk.CTkOptionMenu(deck_row, values=deck_labels or ["Hungarian Vocabulary"], variable=deck).grid(
            row=0, column=1, sticky="w"
        )

        textbox = ctk.CTkTextbox(card, height=220, wrap="word", font=theme.font(theme.FONT_BODY))
        textbox.grid(row=4, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))

        message = ctk.StringVar(value="")

        def preview() -> None:
            pairs = parse_card_batch(textbox.get("1.0", "end"))
            valid = sum(1 for front, back in pairs if front and back)
            invalid = len(pairs) - valid
            if not pairs:
                message.set("Nothing to import yet. Paste some cards above.")
            elif invalid:
                message.set(f"Ready to import {valid} card(s). {invalid} line(s) are missing a 'front - back' dash.")
            else:
                message.set(f"Ready to import {valid} card(s).")

        def do_import() -> None:
            result = self.srs.import_manual_card_batch(
                textbox.get("1.0", "end"),
                deck_id=deck_by_label.get(deck.get(), DEFAULT_DECK_ID),
            )
            if not result.created and not result.skipped:
                message.set("Nothing to import. Paste some cards above.")
                return
            summary = f"Imported {result.created} card(s)."
            if result.skipped:
                summary += f" Skipped {result.skipped} line(s)."
            if result.errors:
                summary += " " + " ".join(result.errors)
            message.set(summary)
            if result.created:
                textbox.delete("1.0", "end")
                messagebox.showinfo("Import Cards", summary)

        buttons = ctk.CTkFrame(card, fg_color="transparent")
        buttons.grid(row=5, column=0, sticky="ew", padx=theme.PAD_LG, pady=(theme.PAD_SM, theme.PAD_SM))
        buttons.grid_columnconfigure((0, 1), weight=1)
        SecondaryButton(buttons, "Preview", command=preview).grid(row=0, column=0, sticky="ew", padx=(0, theme.PAD_SM))
        PrimaryButton(buttons, "Import Cards", command=do_import).grid(row=0, column=1, sticky="ew", padx=(theme.PAD_SM, 0))
        ctk.CTkLabel(
            card,
            textvariable=message,
            text_color=theme.TEXT_SECONDARY,
            anchor="w",
            justify="left",
            wraplength=820,
        ).grid(row=6, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_LG))

    def _render_browser(self, parent) -> None:
        scroll = ctk.CTkScrollableFrame(parent, fg_color="transparent")
        scroll.grid(row=0, column=0, sticky="nsew")
        scroll.grid_columnconfigure(0, weight=1)
        controls = AppCard(scroll, title="Card Browser", subtitle="Search, filter, edit, suspend, reset, or soft-delete SRS cards.")
        controls.grid(row=0, column=0, sticky="ew", pady=(0, theme.PAD_MD))
        controls.grid_columnconfigure((1, 3), weight=1)
        search = ctk.StringVar(value="")
        state = ctk.StringVar(value="all")
        source = ctk.StringVar(value="all")
        unit = ctk.StringVar(value="")
        ctk.CTkLabel(controls, text="Search", text_color=theme.TEXT_SECONDARY).grid(row=2, column=0, sticky="w", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))
        ctk.CTkEntry(controls, textvariable=search).grid(row=2, column=1, sticky="ew", padx=(0, theme.PAD_LG), pady=(0, theme.PAD_SM))
        ctk.CTkLabel(controls, text="State", text_color=theme.TEXT_SECONDARY).grid(row=2, column=2, sticky="w", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))
        ctk.CTkOptionMenu(controls, values=["all", "NEW", "LEARNING", "REVIEW", "RELEARNING", "suspended"], variable=state).grid(row=2, column=3, sticky="ew", padx=(0, theme.PAD_LG), pady=(0, theme.PAD_SM))
        ctk.CTkLabel(controls, text="Source", text_color=theme.TEXT_SECONDARY).grid(row=3, column=0, sticky="w", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))
        ctk.CTkOptionMenu(controls, values=["all", "unit-generated", "manual"], variable=source).grid(row=3, column=1, sticky="ew", padx=(0, theme.PAD_LG), pady=(0, theme.PAD_SM))
        ctk.CTkLabel(controls, text="Unit #", text_color=theme.TEXT_SECONDARY).grid(row=3, column=2, sticky="w", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))
        ctk.CTkEntry(controls, textvariable=unit).grid(row=3, column=3, sticky="ew", padx=(0, theme.PAD_LG), pady=(0, theme.PAD_SM))

        results = ctk.CTkFrame(scroll, fg_color="transparent")
        results.grid(row=1, column=0, sticky="ew")
        results.grid_columnconfigure(0, weight=1)

        def refresh() -> None:
            self._browser_results(results, search.get(), state.get(), source.get(), unit.get())

        PrimaryButton(controls, "Search Cards", command=refresh).grid(
            row=4,
            column=0,
            columnspan=4,
            sticky="ew",
            padx=theme.PAD_LG,
            pady=(theme.PAD_SM, theme.PAD_LG),
        )
        refresh()

    def _browser_results(self, parent, search: str, state: str, source: str, unit: str) -> None:
        def loading() -> None:
            AppCard(parent, title="Searching cards", subtitle="Loading SRS card results...", accent=theme.SOFT_BLUE).grid(
                row=0,
                column=0,
                sticky="ew",
                pady=theme.PAD_SM,
            )

        swap_children(parent, loading)
        def show_cards(cards: list[dict]) -> None:
            try:
                if not parent.winfo_exists():
                    return
            except Exception:
                return
            swap_children(parent, lambda: self._build_browser_result_cards(parent, cards))

        def show_error(exc: BaseException) -> None:
            try:
                if not parent.winfo_exists():
                    return
            except Exception:
                return
            swap_children(
                parent,
                lambda: AppCard(
                    parent,
                    title="Card search failed",
                    subtitle=str(exc) or "Could not load SRS cards.",
                    accent=theme.SOFT_PEACH,
                ).grid(row=0, column=0, sticky="ew", pady=theme.PAD_SM),
            )

        run_background_task(
            self,
            "SRS card browser search",
            lambda: self.srs.search_cards(search=search, state=state, source=source, unit_number=unit, limit=100),
            show_cards,
            on_error=show_error,
        )

    def _build_browser_result_cards(self, parent, cards: list[dict]) -> None:
        if not cards:
            AppCard(parent, title="No cards found", subtitle="Try a broader search or add a manual card.", accent=theme.SOFT_PEACH).grid(
                row=0,
                column=0,
                sticky="ew",
                pady=theme.PAD_SM,
            )
            return
        for row, card in enumerate(cards):
            item = AppCard(parent)
            item.grid(row=row, column=0, sticky="ew", pady=theme.PAD_SM)
            item.grid_columnconfigure(0, weight=1)
            title = f"{card['front']}  ->  {card['back']}"
            ctk.CTkLabel(
                item,
                text=title,
                text_color=theme.TEXT_PRIMARY,
                font=theme.font(theme.FONT_BODY, "bold"),
                anchor="w",
                wraplength=760,
                justify="left",
            ).grid(row=0, column=0, sticky="ew", padx=theme.PAD_LG, pady=(theme.PAD_MD, 2))
            due = card.get("due_at") or "not scheduled"
            tags = ", ".join(_load_tags(card.get("tags")))
            meta = (
                f"{card.get('deck_name')} - {str(card.get('queue_state') or '').upper()} - due {due} - "
                f"interval {card.get('interval_days') or 0}d - ease {float(card.get('ease_factor') or 2.5):.2f} - "
                f"lapses {card.get('lapses') or 0} - reviews {card.get('review_count') or card.get('reviews') or 0} - {tags}"
            )
            ctk.CTkLabel(item, text=meta, text_color=theme.TEXT_SECONDARY, anchor="w", wraplength=760, justify="left").grid(
                row=1,
                column=0,
                sticky="ew",
                padx=theme.PAD_LG,
                pady=(0, theme.PAD_SM),
            )
            actions = ctk.CTkFrame(item, fg_color="transparent")
            actions.grid(row=0, column=1, rowspan=2, sticky="e", padx=theme.PAD_LG, pady=theme.PAD_MD)
            suspended = bool(card.get("is_suspended")) or card.get("queue_state") == "suspended"
            SecondaryButton(actions, "Unsuspend" if suspended else "Suspend", width=96, command=lambda c=card: self._toggle_suspend(c)).grid(row=0, column=0, padx=3)
            SecondaryButton(actions, "Edit", width=70, command=lambda c=card: self._edit_card(c)).grid(row=0, column=1, padx=3)
            SecondaryButton(actions, "Reset", width=70, command=lambda c=card: self._reset_card(c)).grid(row=0, column=2, padx=3)
            SecondaryButton(actions, "Preview", width=78, command=lambda c=card: self._preview_card(c)).grid(row=0, column=3, padx=3)
            DangerButton(actions, "Delete", width=76, command=lambda c=card: self._delete_card(c)).grid(row=0, column=4, padx=3)

    def _toggle_suspend(self, card: dict) -> None:
        suspended = bool(card.get("is_suspended")) or card.get("queue_state") == "suspended"
        self.srs.suspend_card(str(card["id"]), suspended=not suspended)
        self._render_body()

    def _edit_card(self, card: dict) -> None:
        dialog = ctk.CTkToplevel(self)
        dialog.title("Edit Card")
        dialog.geometry("680x560")
        dialog.minsize(560, 480)
        dialog.transient(self.winfo_toplevel())
        dialog.grab_set()
        dialog.grid_columnconfigure(0, weight=1)
        dialog.grid_rowconfigure(0, weight=1)

        panel = ctk.CTkFrame(dialog, fg_color=theme.CARD_BG, border_color=theme.BORDER, border_width=1, corner_radius=theme.RADIUS_LG)
        panel.grid(row=0, column=0, sticky="nsew", padx=theme.PAD_LG, pady=theme.PAD_LG)
        panel.grid_columnconfigure(1, weight=1)
        panel.grid_rowconfigure((7, 8), weight=1)

        ctk.CTkLabel(
            panel,
            text="Edit Card",
            text_color=theme.TEXT_PRIMARY,
            font=theme.font(theme.FONT_HEADING, "bold"),
            anchor="w",
        ).grid(row=0, column=0, columnspan=2, sticky="ew", padx=theme.PAD_LG, pady=(theme.PAD_LG, 2))
        metadata = (
            f"{card.get('deck_name', 'Deck')} - {card.get('card_type', 'card').replace('_', ' ').title()} - "
            f"{card.get('queue_state', 'new')}"
        )
        ctk.CTkLabel(panel, text=metadata, text_color=theme.TEXT_SECONDARY, anchor="w").grid(
            row=1, column=0, columnspan=2, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_MD)
        )

        front = ctk.StringVar(value=str(card.get("front") or ""))
        back = ctk.StringVar(value=str(card.get("back") or ""))
        accepted = ctk.StringVar(value="; ".join(_load_tags(card.get("accepted_answers_json"))))
        front_language = ctk.StringVar(value=str(card.get("front_language") or ""))
        back_language = ctk.StringVar(value=str(card.get("back_language") or ""))
        tags = ctk.StringVar(value=", ".join(_load_tags(card.get("tags"))))

        front_entry = self._edit_entry(panel, 2, "Front", front)
        self._edit_entry(panel, 3, "Back", back)
        self._edit_entry(panel, 4, "Accepted variants", accepted)
        self._edit_entry(panel, 5, "Front language", front_language)
        self._edit_entry(panel, 6, "Back language", back_language)
        example_hu = self._edit_textbox(panel, 7, "Example Hungarian", str(card.get("example_hungarian") or ""))
        example_en = self._edit_textbox(panel, 8, "Example English", str(card.get("example_english") or ""))
        self._edit_entry(panel, 9, "Tags", tags)

        message = ctk.StringVar(value="")
        ctk.CTkLabel(panel, textvariable=message, text_color=theme.WARNING, anchor="w", wraplength=560, justify="left").grid(
            row=10, column=0, columnspan=2, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM)
        )

        actions = ctk.CTkFrame(panel, fg_color="transparent")
        actions.grid(row=11, column=0, columnspan=2, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_LG))
        actions.grid_columnconfigure((0, 1), weight=1)

        def save() -> None:
            try:
                self.srs.update_card_fields(
                    str(card["id"]),
                    front=front.get(),
                    back=back.get(),
                    tags=tags.get(),
                    example_hungarian=example_hu.get("1.0", "end").strip(),
                    example_english=example_en.get("1.0", "end").strip(),
                    accepted_answers=accepted.get(),
                    front_language=front_language.get(),
                    back_language=back_language.get(),
                )
            except ValueError as exc:
                message.set(str(exc))
                return
            dialog.destroy()
            self._render_body()

        SecondaryButton(actions, "Cancel", command=dialog.destroy).grid(row=0, column=0, sticky="ew", padx=(0, theme.PAD_SM))
        PrimaryButton(actions, "Save", command=save).grid(row=0, column=1, sticky="ew", padx=(theme.PAD_SM, 0))
        dialog.after(100, front_entry.focus_set)

    def _edit_entry(self, parent, row: int, label: str, variable: ctk.StringVar) -> ctk.CTkEntry:
        ctk.CTkLabel(parent, text=label, text_color=theme.TEXT_SECONDARY, anchor="w").grid(
            row=row,
            column=0,
            sticky="w",
            padx=theme.PAD_LG,
            pady=(0, theme.PAD_SM),
        )
        entry = ctk.CTkEntry(parent, textvariable=variable)
        entry.grid(row=row, column=1, sticky="ew", padx=(0, theme.PAD_LG), pady=(0, theme.PAD_SM))
        return entry

    def _edit_textbox(self, parent, row: int, label: str, value: str) -> ctk.CTkTextbox:
        ctk.CTkLabel(parent, text=label, text_color=theme.TEXT_SECONDARY, anchor="w").grid(
            row=row,
            column=0,
            sticky="nw",
            padx=theme.PAD_LG,
            pady=(0, theme.PAD_SM),
        )
        box = ctk.CTkTextbox(parent, height=76, wrap="word")
        box.grid(row=row, column=1, sticky="nsew", padx=(0, theme.PAD_LG), pady=(0, theme.PAD_SM))
        if value:
            box.insert("1.0", value)
        return box

    def _reset_card(self, card: dict) -> None:
        self.srs.reset_card_scheduling(str(card["id"]))
        self._render_body()

    def _preview_card(self, card: dict) -> None:
        messagebox.showinfo("Card Preview", f"Front:\n{card.get('front')}\n\nBack:\n{card.get('back')}")

    def _delete_card(self, card: dict) -> None:
        if not messagebox.askyesno("Delete card", "Soft-delete this SRS card?"):
            return
        self.srs.soft_delete_card(str(card["id"]))
        self._render_body()


def _load_tags(value: str | None) -> list[str]:
    if not value:
        return []
    try:
        data = json.loads(value)
    except json.JSONDecodeError:
        return [value]
    if isinstance(data, list):
        return [str(item) for item in data]
    return []
