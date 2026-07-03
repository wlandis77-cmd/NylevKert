from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import customtkinter as ctk

from app.core.models import Course, Lesson, Unit
from app.core.progress_service import ProgressService
from app.gui import theme
from app.gui.components import AppCard, MiniProgressBar, PillBadge, StatCard
from app.gui.widgets import ViewFrame


ACTIVITY_LABELS = {
    "reading": "Reading",
    "listening": "Listening",
    "writing": "Writing",
    "speaking": "Speaking",
    "quiz": "Mini Quiz",
    "unit_test": "Unit Test",
    "translation_tile": "Translation",
}


class StatisticsView(ViewFrame):
    def __init__(self, master, course: Course, progress: ProgressService):
        super().__init__(master)
        self.course = course
        self.progress = progress
        self.render()

    def render(self) -> None:
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)
        scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        scroll.grid(row=0, column=0, sticky="nsew", padx=theme.PAD_LG, pady=theme.PAD_LG)
        scroll.grid_columnconfigure((0, 1, 2, 3), weight=1, uniform="statistics")

        ctk.CTkLabel(
            scroll,
            text="Statistics",
            text_color=theme.TEXT_PRIMARY,
            font=theme.font(30, "bold"),
            anchor="w",
        ).grid(row=0, column=0, columnspan=4, sticky="ew", pady=(0, theme.PAD_MD))

        overview = self._overview_metrics()
        cards = [
            ("Units Complete", f"{overview['units_completed']}/{overview['total_units']}", theme.SOFT_MINT),
            ("Lessons Complete", f"{overview['lessons_completed']}/{overview['total_lessons']}", theme.SOFT_BLUE),
            ("Study Attempts", str(overview["attempts_total"]), theme.SOFT_PURPLE),
            ("Pass Rate", f"{overview['attempt_pass_rate']:.0f}%", theme.SOFT_PEACH),
            ("Translation", f"{overview['translation_passed']}/{overview['translation_attempted']}", theme.SOFT_MINT),
            ("SRS Due", str(overview["srs_due"]), theme.SOFT_PINK),
            ("SRS Retention", f"{overview['srs_retention']:.0f}%", theme.SOFT_MINT),
            ("Words Reviewed", str(overview["words_reviewed"]), theme.SOFT_BLUE),
        ]
        for index, (label, value, accent) in enumerate(cards):
            StatCard(scroll, label, value, accent).grid(
                row=1 + index // 4,
                column=index % 4,
                sticky="nsew",
                padx=self._card_pad(index % 4),
                pady=theme.PAD_SM,
            )

        self._course_chart(scroll, row=3).grid(row=3, column=0, columnspan=2, sticky="nsew", padx=(0, theme.PAD_SM), pady=theme.PAD_MD)
        self._skill_chart(scroll, row=3).grid(row=3, column=2, columnspan=2, sticky="nsew", padx=(theme.PAD_SM, 0), pady=theme.PAD_MD)
        self._activity_chart(scroll).grid(row=4, column=0, columnspan=2, sticky="nsew", padx=(0, theme.PAD_SM), pady=(0, theme.PAD_MD))
        self._srs_chart(scroll).grid(row=4, column=2, columnspan=2, sticky="nsew", padx=(theme.PAD_SM, 0), pady=(0, theme.PAD_MD))
        self._daily_activity_chart(scroll).grid(row=5, column=0, columnspan=4, sticky="ew", pady=(0, theme.PAD_MD))
        self._unit_table(scroll).grid(row=6, column=0, columnspan=4, sticky="ew", pady=(0, theme.PAD_LG))

    def _overview_metrics(self) -> dict[str, Any]:
        total_units = len(self.course.units)
        units_completed = sum(1 for unit in self.course.units if self.progress.get_unit_progress(unit.id).get("completed"))
        lessons = [(unit, lesson) for unit in self.course.units for lesson in unit.lessons]
        lessons_completed = sum(
            1 for unit, lesson in lessons if self.progress.get_lesson_progress(unit.id, lesson.id).get("completed")
        )
        attempt_row = self.progress.db.query_one(
            """
            SELECT COUNT(*) AS attempts,
                   SUM(CASE WHEN passed = 1 THEN 1 ELSE 0 END) AS passed
            FROM activity_attempts
            WHERE course_id = ?
            """,
            (self.course.course_id,),
        )
        attempts_total = int(attempt_row["attempts"] or 0) if attempt_row else 0
        attempts_passed = int(attempt_row["passed"] or 0) if attempt_row else 0
        translation_total = self.progress.db.query_one(
            "SELECT COUNT(*) AS count FROM translation_tile_prompts WHERE course_id = ? AND status = 'ready'",
            (self.course.course_id,),
        )
        translation_prompt_ids = [
            str(row["prompt_id"])
            for row in self.progress.db.query_all(
                "SELECT prompt_id FROM translation_tile_prompts WHERE course_id = ? AND status = 'ready'",
                (self.course.course_id,),
            )
        ]
        translation_attempted = len(self.progress.get_attempted_translation_tile_prompt_ids(translation_prompt_ids))
        translation_passed = len(self.progress.get_completed_translation_tile_prompt_ids(translation_prompt_ids))
        srs_stats = self.progress.srs.get_stats()
        return {
            "total_units": total_units,
            "units_completed": units_completed,
            "total_lessons": len(lessons),
            "lessons_completed": lessons_completed,
            "attempts_total": attempts_total,
            "attempt_pass_rate": (attempts_passed / attempts_total * 100) if attempts_total else 0.0,
            "translation_total": int(translation_total["count"] or 0) if translation_total else 0,
            "translation_attempted": translation_attempted,
            "translation_passed": translation_passed,
            "srs_due": int(srs_stats.get("due_today", 0)),
            "srs_retention": float(srs_stats.get("retention", 0.0)) * 100,
            "words_reviewed": self._words_reviewed(),
        }

    def _course_chart(self, parent, row: int) -> AppCard:
        del row
        card = AppCard(parent, title="Course Completion", subtitle="Playable units and their Lesson 1-8 readiness.")
        chart_row = card._content_row
        for index, unit in enumerate(self.course.units[:12]):
            percent = self._unit_percent(unit)
            self._bar_row(card, chart_row + index, self._unit_label(unit), percent, theme.PRIMARY)
        if len(self.course.units) > 12:
            ctk.CTkLabel(
                card,
                text=f"{len(self.course.units) - 12} more playable units are loaded.",
                text_color=theme.MUTED,
                anchor="w",
            ).grid(row=chart_row + 12, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_LG))
        return card

    def _skill_chart(self, parent, row: int) -> AppCard:
        del row
        card = AppCard(parent, title="Skill Strength", subtitle="Average saved score or completion by skill.")
        for index, (label, percent) in enumerate(self._skill_scores()):
            self._bar_row(card, card._content_row + index, label, percent, theme.SECONDARY)
        return card

    def _activity_chart(self, parent) -> AppCard:
        card = AppCard(parent, title="Attempts By Activity", subtitle="All saved learner submissions.")
        counts = self._activity_counts()
        max_count = max(counts.values(), default=1)
        for index, (activity_type, label) in enumerate(ACTIVITY_LABELS.items()):
            value = counts.get(activity_type, 0)
            self._count_bar_row(card, card._content_row + index, label, value, max_count, theme.PRIMARY)
        return card

    def _srs_chart(self, parent) -> AppCard:
        card = AppCard(parent, title="Vocabulary SRS", subtitle="Current global review queue shape.")
        stats = self.progress.srs.get_stats()
        rows = [
            ("Due", int(stats.get("due_today", 0)), theme.DANGER),
            ("New", int(stats.get("new_cards", 0)), theme.SECONDARY),
            ("Learning", int(stats.get("learning_cards", 0)), theme.PRIMARY),
            ("Review", int(stats.get("review_cards", 0)), theme.SUCCESS),
            ("Mature", int(stats.get("mature_cards", 0)), theme.WARNING),
            ("Suspended", int(stats.get("suspended_cards", 0)), theme.MUTED),
        ]
        max_count = max((value for _label, value, _color in rows), default=1)
        for index, (label, value, color) in enumerate(rows):
            self._count_bar_row(card, card._content_row + index, label, value, max_count, color)
        return card

    def _daily_activity_chart(self, parent) -> AppCard:
        card = AppCard(parent, title="Last 7 Days", subtitle="Course submissions and SRS reviews by day.")
        days = self._daily_counts()
        max_count = max((count for _label, count in days), default=1)
        grid = ctk.CTkFrame(card, fg_color="transparent")
        grid.grid(row=card._content_row, column=0, sticky="ew", padx=theme.PAD_LG, pady=(theme.PAD_SM, theme.PAD_LG))
        grid.grid_columnconfigure(tuple(range(7)), weight=1, uniform="daily")
        for column, (label, count) in enumerate(days):
            day = ctk.CTkFrame(grid, fg_color="transparent")
            day.grid(row=0, column=column, sticky="nsew", padx=theme.PAD_SM)
            day.grid_rowconfigure(0, weight=1)
            bar_height = max(8, int(96 * (count / max_count))) if max_count else 8
            spacer = ctk.CTkFrame(day, fg_color="transparent", height=max(0, 104 - bar_height))
            spacer.grid(row=0, column=0, sticky="nsew")
            ctk.CTkFrame(day, fg_color=theme.PRIMARY, corner_radius=theme.RADIUS_SM, height=bar_height).grid(
                row=1, column=0, sticky="sew"
            )
            ctk.CTkLabel(day, text=str(count), text_color=theme.TEXT_PRIMARY, font=theme.font(theme.FONT_SMALL, "bold")).grid(
                row=2, column=0, sticky="ew", pady=(theme.PAD_SM, 0)
            )
            ctk.CTkLabel(day, text=label, text_color=theme.MUTED, font=theme.font(theme.FONT_SMALL)).grid(
                row=3, column=0, sticky="ew"
            )
        return card

    def _unit_table(self, parent) -> AppCard:
        card = AppCard(parent, title="Playable Unit Details", subtitle="Completion, readiness, and best unit-test score.")
        row = card._content_row
        for unit in self.course.units:
            progress = self.progress.get_unit_progress(unit.id)
            percent = self._unit_percent(unit)
            line = ctk.CTkFrame(card, fg_color="transparent")
            line.grid(row=row, column=0, sticky="ew", padx=theme.PAD_LG, pady=theme.PAD_SM)
            line.grid_columnconfigure(1, weight=1)
            ctk.CTkLabel(
                line,
                text=self._unit_label(unit),
                text_color=theme.TEXT_PRIMARY,
                font=theme.font(theme.FONT_BODY, "bold"),
                anchor="w",
                width=220,
            ).grid(row=0, column=0, sticky="w", padx=(0, theme.PAD_MD))
            MiniProgressBar(line, percent / 100).grid(row=0, column=1, sticky="ew", padx=(0, theme.PAD_MD))
            ctk.CTkLabel(line, text=f"{percent:.0f}%", text_color=theme.TEXT_SECONDARY, width=54).grid(row=0, column=2)
            status = "complete" if progress.get("completed") else "ready" if progress.get("unlocked") else "locked"
            PillBadge(line, "", status=status).grid(row=0, column=3, padx=(theme.PAD_MD, 0))
            ctk.CTkLabel(
                line,
                text=f"Best {float(progress.get('best_score') or 0):.0f}%",
                text_color=theme.MUTED,
                width=82,
            ).grid(row=0, column=4, padx=(theme.PAD_MD, 0))
            row += 1
        return card

    def _bar_row(self, parent, row: int, label: str, percent: float, color: str) -> None:
        line = ctk.CTkFrame(parent, fg_color="transparent")
        line.grid(row=row, column=0, sticky="ew", padx=theme.PAD_LG, pady=theme.PAD_SM)
        line.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(line, text=label, text_color=theme.TEXT_PRIMARY, anchor="w", width=150).grid(row=0, column=0, sticky="w")
        bar = ctk.CTkProgressBar(
            line,
            height=16,
            corner_radius=theme.RADIUS_SM,
            fg_color=theme.SOFT_GRAY,
            progress_color=color,
        )
        bar.grid(row=0, column=1, sticky="ew", padx=theme.PAD_MD)
        bar.set(max(0.0, min(1.0, percent / 100)))
        ctk.CTkLabel(line, text=f"{percent:.0f}%", text_color=theme.TEXT_SECONDARY, width=48).grid(row=0, column=2)

    def _count_bar_row(self, parent, row: int, label: str, value: int, max_value: int, color: str) -> None:
        percent = (value / max_value * 100) if max_value else 0.0
        line = ctk.CTkFrame(parent, fg_color="transparent")
        line.grid(row=row, column=0, sticky="ew", padx=theme.PAD_LG, pady=theme.PAD_SM)
        line.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(line, text=label, text_color=theme.TEXT_PRIMARY, anchor="w", width=120).grid(row=0, column=0, sticky="w")
        bar = ctk.CTkProgressBar(
            line,
            height=16,
            corner_radius=theme.RADIUS_SM,
            fg_color=theme.SOFT_GRAY,
            progress_color=color,
        )
        bar.grid(row=0, column=1, sticky="ew", padx=theme.PAD_MD)
        bar.set(max(0.0, min(1.0, percent / 100)))
        ctk.CTkLabel(line, text=str(value), text_color=theme.TEXT_SECONDARY, width=48).grid(row=0, column=2)

    def _skill_scores(self) -> list[tuple[str, float]]:
        buckets: dict[str, list[float]] = {
            "Vocabulary": [],
            "Grammar": [],
            "Listening": [],
            "Reading": [],
            "Writing": [],
            "Speaking": [],
            "Mini Quiz": [],
        }
        for unit in self.course.units:
            for lesson in unit.lessons:
                data = self.progress.get_lesson_progress(unit.id, lesson.id)
                self._collect_lesson_skill_scores(lesson, data, buckets)
        return [(label, sum(values) / len(values) if values else 0.0) for label, values in buckets.items()]

    def _collect_lesson_skill_scores(self, lesson: Lesson, data: dict[str, Any], buckets: dict[str, list[float]]) -> None:
        if lesson.vocabulary:
            buckets["Vocabulary"].append(100.0 if data.get("vocab_done") else 0.0)
        if lesson.has_grammar_content():
            buckets["Grammar"].append(100.0 if data.get("grammar_done") else 0.0)
        if lesson.listening_items:
            buckets["Listening"].append(float(data.get("listening_score") or 0))
        if lesson.reading_items:
            buckets["Reading"].append(float(data.get("reading_score") or 0))
        if lesson.writing_prompts:
            buckets["Writing"].append(float(data.get("writing_score") or 0))
        if lesson.speaking_prompts:
            buckets["Speaking"].append(float(data.get("speaking_score") or 0))
        if lesson.quiz:
            buckets["Mini Quiz"].append(float(data.get("quiz_score") or 0))

    def _activity_counts(self) -> dict[str, int]:
        rows = self.progress.db.query_all(
            """
            SELECT activity_type, COUNT(*) AS count
            FROM activity_attempts
            WHERE course_id = ?
            GROUP BY activity_type
            """,
            (self.course.course_id,),
        )
        return {str(row["activity_type"]): int(row["count"] or 0) for row in rows}

    def _daily_counts(self) -> list[tuple[str, int]]:
        today = datetime.now(timezone.utc).date()
        days = [today - timedelta(days=offset) for offset in range(6, -1, -1)]
        labels = {day.isoformat(): day.strftime("%a") for day in days}
        counts = {day.isoformat(): 0 for day in days}
        rows = self.progress.db.query_all(
            """
            SELECT substr(created_at, 1, 10) AS day, COUNT(*) AS count
            FROM activity_attempts
            WHERE course_id = ? AND created_at >= ?
            GROUP BY substr(created_at, 1, 10)
            """,
            (self.course.course_id, days[0].isoformat()),
        )
        for row in rows:
            day = str(row["day"] or "")
            if day in counts:
                counts[day] += int(row["count"] or 0)
        srs_rows = self.progress.db.query_all(
            """
            SELECT substr(reviewed_at, 1, 10) AS day, COUNT(*) AS count
            FROM srs_review_log
            WHERE reviewed_at >= ?
            GROUP BY substr(reviewed_at, 1, 10)
            """,
            (days[0].isoformat(),),
        )
        for row in srs_rows:
            day = str(row["day"] or "")
            if day in counts:
                counts[day] += int(row["count"] or 0)
        return [(labels[day], counts[day]) for day in counts]

    def _unit_percent(self, unit: Unit) -> float:
        total_steps = len(unit.lessons) + 1
        completed = sum(
            1 for lesson in unit.lessons if self.progress.get_lesson_progress(unit.id, lesson.id).get("completed")
        )
        if self.progress.get_unit_progress(unit.id).get("completed"):
            completed += 1
        return completed / total_steps * 100 if total_steps else 0.0

    def _unit_label(self, unit: Unit) -> str:
        number = unit.unit_number or unit.number
        return f"Unit {number}: {unit.title}" if number else unit.title

    def _words_reviewed(self) -> int:
        row = self.progress.db.query_one(
            """
            SELECT COUNT(*) AS count
            FROM srs_cards
            WHERE is_deleted = 0 AND reviews > 0
            """,
        )
        return int(row["count"] or 0) if row else 0

    def _card_pad(self, column: int) -> tuple[int, int]:
        return (0 if column == 0 else theme.PAD_SM, 0 if column == 3 else theme.PAD_SM)


ProgressView = StatisticsView
