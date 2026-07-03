from __future__ import annotations

import customtkinter as ctk

from app.core.models import Course, Unit
from app.core.progress_service import ProgressService
from app.gui import theme
from app.gui.branding import load_brand_image
from app.gui.components import AppCard, MiniProgressBar, PrimaryButton, SecondaryButton
from app.gui.widgets import ViewFrame


class DashboardView(ViewFrame):
    def __init__(self, master, app, course: Course, progress: ProgressService):
        super().__init__(master)
        self.app = app
        self.course = course
        self.progress = progress
        self.render()

    def render(self) -> None:
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        content = ctk.CTkFrame(self, fg_color="transparent")
        content.grid(row=0, column=0, sticky="nsew", padx=theme.PAD_LG, pady=theme.PAD_LG)
        content.grid_columnconfigure((0, 1, 2, 3), weight=1, uniform="dashboard_tiles")
        content.grid_rowconfigure(2, weight=1)

        unit = self._current_unit()
        unit_percent = self._unit_percent(unit)
        due_count = self.progress.due_vocab_count()
        units_completed, total_units = self._unit_counts()
        words_reviewed = self._words_reviewed()
        stats = self.progress.srs.get_stats()

        hero = AppCard(content, accent=theme.SOFT_PURPLE)
        hero.grid(row=0, column=0, columnspan=4, sticky="ew", pady=(0, theme.PAD_MD))
        hero.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            hero,
            text="Continue Learning",
            text_color=theme.TEXT_PRIMARY,
            font=theme.font(30, "bold"),
            anchor="w",
        ).grid(row=0, column=0, sticky="ew", padx=theme.PAD_XL, pady=(theme.PAD_LG, 2))
        ctk.CTkLabel(
            hero,
            text=f"Current course: {self.course.language}",
            text_color=theme.TEXT_SECONDARY,
            anchor="w",
        ).grid(row=1, column=0, sticky="ew", padx=theme.PAD_XL)
        ctk.CTkLabel(
            hero,
            text=f"{unit.title if unit else 'No unit loaded'} - {unit_percent:.0f}% complete",
            text_color=theme.TEXT_SECONDARY,
            anchor="w",
        ).grid(row=2, column=0, sticky="ew", padx=theme.PAD_XL, pady=(2, theme.PAD_MD))
        progress_row = ctk.CTkFrame(hero, fg_color="transparent")
        progress_row.grid(row=3, column=0, sticky="ew", padx=theme.PAD_XL, pady=(0, theme.PAD_LG))
        progress_row.grid_columnconfigure(0, weight=1)
        MiniProgressBar(progress_row, unit_percent / 100).grid(row=0, column=0, sticky="ew")
        logo = load_brand_image("icon", max_width=78, max_height=92)
        action_column = 1
        if logo:
            logo_label = ctk.CTkLabel(hero, text="", image=logo, fg_color="transparent")
            logo_label._brand_image = logo
            logo_label.grid(row=0, column=1, rowspan=4, sticky="e", padx=(theme.PAD_MD, 0), pady=theme.PAD_LG)
            action_column = 2
        PrimaryButton(hero, "Continue Learning", command=self._continue_lesson, width=178).grid(
            row=0, column=action_column, rowspan=4, sticky="e", padx=theme.PAD_XL, pady=theme.PAD_LG
        )

        self._progress_snapshot(content, units_completed, total_units, unit_percent, words_reviewed, due_count).grid(
            row=1,
            column=0,
            columnspan=4,
            sticky="ew",
            pady=(0, theme.PAD_MD),
        )
        self._navigation_tiles(content, start_row=2, due_count=due_count, stats=stats)

    def _progress_snapshot(
        self,
        parent,
        units_completed: int,
        total_units: int,
        unit_percent: float,
        words_reviewed: int,
        due_count: int,
    ) -> AppCard:
        card = AppCard(parent, title="Progress Snapshot", subtitle="Units, study activity, and due review.")
        card.grid_columnconfigure((0, 1, 2, 3), weight=1, uniform="progress_stats")
        card.grid_rowconfigure(2, weight=1, minsize=84)
        stats = [
            ("Units Complete", f"{units_completed}/{total_units}", theme.SOFT_MINT),
            ("Current Unit", f"{unit_percent:.0f}%", theme.SOFT_PURPLE),
            ("Words Reviewed", str(words_reviewed), theme.SOFT_BLUE),
            ("Review Due", str(due_count), theme.SOFT_PINK),
        ]
        for column, (label, value, accent) in enumerate(stats):
            self._stat_cell(card, column, label, value, accent)
        return card

    def _stat_cell(self, parent, column: int, label: str, value: str, accent: str) -> None:
        cell = ctk.CTkFrame(parent, fg_color=accent, corner_radius=theme.RADIUS_MD)
        cell.grid(row=2, column=column, sticky="nsew", padx=(theme.PAD_LG if column == 0 else theme.PAD_SM, theme.PAD_LG if column == 3 else theme.PAD_SM), pady=(0, theme.PAD_LG))
        cell.grid_columnconfigure(0, weight=1)
        cell.grid_rowconfigure(1, weight=1)
        ctk.CTkLabel(
            cell,
            text=label,
            text_color=theme.TEXT_SECONDARY,
            font=theme.font(theme.FONT_SMALL, "bold"),
            anchor="w",
        ).grid(row=0, column=0, sticky="ew", padx=theme.PAD_MD, pady=(theme.PAD_MD, 0))
        ctk.CTkLabel(
            cell,
            text=value,
            text_color=theme.TEXT_PRIMARY,
            font=theme.font(24, "bold"),
            anchor="w",
        ).grid(row=1, column=0, sticky="ew", padx=theme.PAD_MD, pady=(2, theme.PAD_MD))

    def _navigation_tiles(
        self,
        parent,
        *,
        start_row: int,
        due_count: int,
        stats: dict,
    ) -> None:
        tiles = [
            {
                "title": "Vocabulary Review",
                "icon": "🗂️",
                "icon_bg": theme.SOFT_PINK,
                "subtitle": f"{due_count} cards due" if due_count else "No cards due right now",
                "meta": f"{stats.get('new_available_today', 0)} new available",
                "action": "Review",
                "command": self.app.show_vocabulary,
            },
            {
                "title": "Translation",
                "icon": "🧩",
                "icon_bg": theme.SOFT_BLUE,
                "subtitle": "Sentence builder practice",
                "meta": "Tile and typing modes",
                "action": "Practice",
                "command": self.app.show_translation,
            },
            {
                "title": "Verb Conjugation",
                "icon": "🔁",
                "icon_bg": theme.SOFT_PURPLE,
                "subtitle": "Verified Hungarian verb forms",
                "meta": "Conjugated and derived forms",
                "action": "Practice",
                "command": self.app.show_verb_conjugation,
            },
            {
                "title": "Case Endings",
                "icon": "🔤",
                "icon_bg": theme.SOFT_MINT,
                "subtitle": "Verified noun case forms",
                "meta": "Singular and plural drills",
                "action": "Practice",
                "command": self.app.show_case_endings,
            },
        ]
        last_column = len(tiles) - 1
        for column, tile in enumerate(tiles):
            padx = (
                0 if column == 0 else theme.PAD_SM,
                0 if column == last_column else theme.PAD_SM,
            )
            self._nav_tile(parent, tile).grid(row=start_row, column=column, sticky="nsew", padx=padx, pady=(0, theme.PAD_MD))

    def _nav_tile(self, parent, tile: dict) -> AppCard:
        card = AppCard(parent, accent=theme.CARD_BG)
        card.grid_columnconfigure(0, weight=1)
        card.grid_rowconfigure(4, weight=1)
        ctk.CTkLabel(
            card,
            text=str(tile["icon"]),
            width=46,
            height=46,
            fg_color=tile.get("icon_bg") or theme.SOFT_PURPLE,
            corner_radius=23,
            font=theme.font(22),
            text_color=theme.TEXT_PRIMARY,
        ).grid(row=0, column=0, sticky="w", padx=theme.PAD_LG, pady=(theme.PAD_LG, theme.PAD_SM))
        ctk.CTkLabel(
            card,
            text=str(tile["title"]),
            text_color=theme.TEXT_PRIMARY,
            font=theme.font(theme.FONT_SUBHEADING, "bold"),
            anchor="w",
            wraplength=220,
            justify="left",
        ).grid(row=1, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, 2))
        ctk.CTkLabel(
            card,
            text=str(tile["subtitle"]),
            text_color=theme.TEXT_SECONDARY,
            font=theme.font(theme.FONT_BODY),
            anchor="w",
            wraplength=220,
            justify="left",
        ).grid(row=2, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, 2))
        ctk.CTkLabel(
            card,
            text=str(tile["meta"]),
            text_color=theme.MUTED,
            font=theme.font(theme.FONT_SMALL, "bold"),
            anchor="w",
            wraplength=220,
            justify="left",
        ).grid(row=3, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))
        SecondaryButton(card, str(tile["action"]), command=tile["command"]).grid(
            row=5,
            column=0,
            sticky="ew",
            padx=theme.PAD_LG,
            pady=(0, theme.PAD_LG),
        )
        return card

    def _continue_lesson(self) -> None:
        for unit in self.course.units:
            if not self.progress.get_unit_progress(unit.id).get("unlocked"):
                continue
            for lesson in unit.lessons:
                if not self.progress.get_lesson_progress(unit.id, lesson.id).get("completed"):
                    self.app.show_lesson(unit.id, lesson.id)
                    return
            if self.progress.unit_test_unlocked(unit):
                self.app.show_unit_test(unit.id)
                return
        if self.course.units:
            self.app.show_unit(self.course.units[0].id)

    def _current_unit(self) -> Unit | None:
        for unit in self.course.units:
            progress = self.progress.get_unit_progress(unit.id)
            if progress.get("unlocked") and not progress.get("completed"):
                return unit
        return self.course.units[0] if self.course.units else None

    def _unit_percent(self, unit: Unit | None) -> float:
        if not unit:
            return 0.0
        total_steps = len(unit.lessons) + 1
        completed = sum(
            1 for lesson in unit.lessons if self.progress.get_lesson_progress(unit.id, lesson.id).get("completed")
        )
        if self.progress.get_unit_progress(unit.id).get("completed"):
            completed += 1
        return completed / total_steps * 100 if total_steps else 0.0

    def _unit_counts(self) -> tuple[int, int]:
        completed = sum(1 for unit in self.course.units if self.progress.get_unit_progress(unit.id).get("completed"))
        return completed, len(self.course.units)

    def _words_reviewed(self) -> int:
        row = self.progress.db.query_one(
            """
            SELECT COUNT(*) AS count
            FROM srs_cards
            WHERE is_deleted = 0 AND reviews > 0
            """,
        )
        return int(row["count"] or 0) if row else 0
