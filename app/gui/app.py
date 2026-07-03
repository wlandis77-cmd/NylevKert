from __future__ import annotations

import logging
import os
import threading
import time
from pathlib import Path
from typing import Callable
from tkinter import messagebox

import customtkinter as ctk

from app.ai.chat import AIChatService
from app.ai.gemini_provider import DEFAULT_GEMINI_MODEL
from app.ai.grading import WritingGrader
from app.ai.groq_provider import DEFAULT_GROQ_FALLBACK_MODEL, DEFAULT_GROQ_MODEL
from app.audio.playback import PlaybackService
from app.audio.recorder import RecordingService
from app.audio.transcriber import TranscriptionService
from app.audio.tts import TTSService
from app.core.curriculum_loader import CurriculumLoader
from app.core.diagnostics import log_exception
from app.core.dictionary_models import DictionaryLookupResult
from app.core.dictionary_lookup import DEFAULT_KAIKKI_SQLITE_PATH, HungarianDictionaryLookupService
from app.core.learning_path import get_next_recommended_unit, unit_is_openable
from app.identity import APP_NAME, DEBUG_ENV_VAR, LEGACY_DEBUG_ENV_VAR, database_path
from app.core.models import Course
from app.core.pronunciation_service import PronunciationService
from app.core.progress_service import ProgressService
from app.core.scoring import ScoringService
from app.core.translation_tiles import TranslationTileService
from app.gui.ai_chat_view import AIChatView
from app.gui.dashboard import DashboardView
from app.gui.case_practice_view import CasePracticeView
from app.gui.grammar_view import GrammarLibraryView
from app.gui.import_view import ImportUnitView
from app.gui.lesson_view import LessonView, UnitTestView
from app.gui.progress_view import StatisticsView
from app.gui.review_view import ReviewView
from app.gui.settings_view import SettingsView
from app.gui.textbook_view import TextbookView
from app.gui.translation_tile_view import TranslationTilePracticeView
from app.gui import theme
from app.gui.branding import brand_label, set_window_icon
from app.gui.components import PrimaryButton
from app.gui.unit_data_view import UnitDataLookupView
from app.gui.unit_view import UnitView
from app.gui.verb_practice_view import VerbPracticeView
from app.gui.widgets import clear_frame, defer_destroy
from app.storage.database import Database
from app.storage.settings_store import SettingsStore

PERF_LOGGER = logging.getLogger("nyelvkert.performance")


def _debug_enabled() -> bool:
    return os.environ.get(DEBUG_ENV_VAR) == "1" or os.environ.get(LEGACY_DEBUG_ENV_VAR) == "1"


class NyelvKertApp(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()
        self.title(APP_NAME)
        set_window_icon(self)
        self.geometry("1240x820")
        self.minsize(1100, 720)
        theme.setup_theme()

        self.root_dir = Path.cwd()
        self._configure_performance_logging()
        self.course: Course = CurriculumLoader(self.root_dir / "curriculum").load("hungarian")
        self.db = Database(database_path(self.root_dir))
        self.settings = SettingsStore(self.db, self.root_dir / "data" / "local_secrets.json")
        self.sidebar: ctk.CTkFrame | None = None
        self.content: ctk.CTkFrame | None = None
        self.nav_buttons: dict[str, ctk.CTkButton] = {}
        self._view_request_id = 0
        self._ensure_default_settings()
        self.apply_appearance_mode(
            self.settings.get("appearance_mode", theme.DEFAULT_APPEARANCE_MODE),
            persist=False,
            rebuild=False,
        )
        self.progress = ProgressService(self.db, self.course)
        self.translation_tiles = TranslationTileService(self.db, self.course.course_id)
        self.scoring = ScoringService()
        self.tts = TTSService(self.root_dir / "app" / "assets" / "audio_cache")
        self.playback = PlaybackService()
        self.dictionary_lookup = HungarianDictionaryLookupService(self.root_dir / DEFAULT_KAIKKI_SQLITE_PATH)
        self.pronunciation = PronunciationService(self.play_text_async)
        self.recorder = RecordingService()
        self.transcriber = TranscriptionService(self.settings.get("whisper_model_size", "tiny"))
        self.grader = WritingGrader(self.settings)
        self.chat_service = AIChatService(self.settings)

        if self.settings.get_bool("first_run_complete", False):
            self._build_shell()
            self.show_dashboard()
        else:
            self.show_welcome()

    def _configure_performance_logging(self) -> None:
        log_path = self.root_dir / "diagnostics" / "performance.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        existing_paths = {
            Path(getattr(handler, "baseFilename", "")).resolve()
            for handler in PERF_LOGGER.handlers
            if getattr(handler, "baseFilename", "")
        }
        if log_path.resolve() not in existing_paths:
            handler = logging.FileHandler(log_path, encoding="utf-8")
            handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
            PERF_LOGGER.addHandler(handler)
        PERF_LOGGER.setLevel(logging.INFO)
        PERF_LOGGER.propagate = False

    def _ensure_default_settings(self) -> None:
        defaults = {
            "ai_provider": "groq",
            "tts_voice": "hu-HU-NoemiNeural",
            "whisper_model_size": "tiny",
            "openai_model": "gpt-4o-mini",
            "gemini_model": DEFAULT_GEMINI_MODEL,
            "groq_model": DEFAULT_GROQ_MODEL,
            "groq_fallback_model": DEFAULT_GROQ_FALLBACK_MODEL,
            "appearance_mode": theme.DEFAULT_APPEARANCE_MODE,
        }
        for key, value in defaults.items():
            if self.settings.get(key, "") == "":
                self.settings.set(key, value)

    def refresh_services(self) -> None:
        self.transcriber = TranscriptionService(self.settings.get("whisper_model_size", "tiny"))
        self.grader = WritingGrader(self.settings)
        self.chat_service = AIChatService(self.settings)

    def apply_appearance_mode(self, mode: str, persist: bool = True, rebuild: bool = True) -> str:
        selected_mode = theme.setup_theme(mode)
        if persist:
            self.settings.set("appearance_mode", selected_mode)
        self.configure(fg_color=theme.APP_BG)
        sidebar = getattr(self, "sidebar", None)
        content = getattr(self, "content", None)
        if sidebar is not None and sidebar.winfo_exists():
            sidebar.configure(fg_color=theme.SIDEBAR_BG)
        if content is not None and content.winfo_exists():
            content.configure(fg_color=theme.APP_BG)
        if rebuild:
            if self.settings.get_bool("first_run_complete", False):
                self._build_shell()
                self.show_settings()
            else:
                self.show_welcome()
        return selected_mode

    def reload_curriculum_after_import(self) -> None:
        started = time.perf_counter()
        CurriculumLoader.clear_cache()
        self.course = CurriculumLoader(self.root_dir / "curriculum").load("hungarian")
        self.progress = ProgressService(self.db, self.course)
        self.translation_tiles = TranslationTileService(self.db, self.course.course_id)
        PERF_LOGGER.info("Curriculum reload after import completed in %.3fs", time.perf_counter() - started)

    def show_welcome(self) -> None:
        clear_frame(self)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)
        frame = ctk.CTkFrame(
            self,
            corner_radius=theme.RADIUS_LG,
            fg_color=theme.CARD_BG,
            border_color=theme.BORDER,
            border_width=1,
        )
        frame.grid(row=0, column=0, sticky="nsew", padx=42, pady=42)
        frame.grid_columnconfigure(0, weight=1)
        brand = ctk.CTkFrame(frame, fg_color="transparent")
        brand.grid(row=0, column=0, sticky="ew", padx=34, pady=(26, 4))
        brand.grid_columnconfigure(1, weight=1)
        brand_label(brand, "icon", 92, 96, fallback_text="", fg_color="transparent").grid(
            row=0, column=0, sticky="w", padx=(0, 14)
        )
        brand_label(
            brand,
            "wordmark",
            520,
            130,
            text_color=theme.TEXT_PRIMARY,
            font=theme.font(38, "bold"),
            fg_color="transparent",
        ).grid(
            row=0, column=1, sticky="w"
        )
        ctk.CTkLabel(
            frame,
            text="Local structured Hungarian study with optional AI practice and writing feedback.",
            text_color=theme.TEXT_SECONDARY,
            font=theme.font(16),
            anchor="w",
        ).grid(row=1, column=0, sticky="ew", padx=34, pady=(0, 22))
        ctk.CTkLabel(
            frame,
            text="AI features are optional. You can add a user-provided key now or start without one.",
            text_color=theme.TEXT_PRIMARY,
            wraplength=780,
            justify="left",
        ).grid(row=2, column=0, sticky="ew", padx=34, pady=(0, 12))
        provider = ctk.StringVar(value=self.settings.get("ai_provider", "groq"))
        key = ctk.CTkEntry(frame, show="*", placeholder_text="API key")
        ctk.CTkOptionMenu(frame, values=["none", "groq", "openai", "gemini"], variable=provider).grid(
            row=3, column=0, sticky="ew", padx=34, pady=(0, 8)
        )
        key.grid(row=4, column=0, sticky="ew", padx=34, pady=(0, 8))
        note = "Secrets use OS keyring when available." if self.settings.keyring_available else "Keyring unavailable: a local fallback secret file will be used."
        ctk.CTkLabel(frame, text=note, text_color=theme.WARNING if not self.settings.keyring_available else theme.SUCCESS).grid(
            row=5, column=0, sticky="ew", padx=34, pady=(0, 22)
        )

        def begin() -> None:
            self.settings.set("ai_provider", provider.get())
            if provider.get() != "none" and key.get().strip():
                self.settings.set_api_key(provider.get(), key.get().strip())
            self.settings.set("first_run_complete", "1")
            self.refresh_services()
            self._build_shell()
            self.show_dashboard()

        PrimaryButton(frame, text="Begin Placeholder Unit", command=begin).grid(
            row=6, column=0, sticky="ew", padx=34, pady=(0, 34)
        )

    def _build_shell(self) -> None:
        clear_frame(self)
        self.grid_columnconfigure(0, weight=0)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self.nav_buttons = {}
        self.sidebar = ctk.CTkFrame(self, width=theme.SIDEBAR_WIDTH, corner_radius=0, fg_color=theme.SIDEBAR_BG)
        self.sidebar.grid(row=0, column=0, sticky="ns")
        self.sidebar.grid_propagate(False)
        self.content = ctk.CTkFrame(self, corner_radius=0, fg_color=theme.APP_BG)
        self.content.grid(row=0, column=1, sticky="nsew")
        self.content.grid_columnconfigure(0, weight=1)
        self.content.grid_rowconfigure(0, weight=1)
        brand_label(
            self.sidebar,
            "wordmark",
            174,
            56,
            text_color=theme.TEXT_PRIMARY,
            font=theme.font(24, "bold"),
            fg_color="transparent",
        ).pack(
            anchor="w", padx=18, pady=(22, 18)
        )
        nav = [
            ("home", "Home", self.show_dashboard),
            ("learn", "Learn", self.show_learn),
            ("translation", "Translation", self.show_translation),
            ("ai_chat", "AI Chat", self.show_ai_chat),
            ("textbook", "Textbook", self.show_textbook),
            ("vocabulary", "Vocabulary", self.show_vocabulary),
            ("verb_conjugation", "Verb Conjugation", self.show_verb_conjugation),
            ("case_endings", "Case Endings", self.show_case_endings),
            ("unit_data", "Unit Data", self.show_unit_data),
            ("statistics", "Statistics", self.show_statistics),
            ("import", "Import", self.show_import),
            ("settings", "Settings", self.show_settings),
        ]
        for key, text, command in nav:
            button = ctk.CTkButton(
                self.sidebar,
                text=text,
                command=command,
                height=38,
                corner_radius=theme.RADIUS_MD,
                fg_color="transparent",
                hover_color=theme.SOFT_PURPLE,
                text_color=theme.TEXT_SECONDARY,
                anchor="w",
                font=theme.font(theme.FONT_BODY, "bold"),
            )
            button.pack(
                fill="x", padx=14, pady=5
            )
            self.nav_buttons[key] = button
        ctk.CTkLabel(
            self.sidebar,
            text="Local curriculum",
            text_color=theme.MUTED,
            font=theme.font(theme.FONT_SMALL),
        ).pack(side="bottom", anchor="w", padx=18, pady=18)

    def _set_active_nav(self, key: str) -> None:
        for nav_key, button in self.nav_buttons.items():
            selected = nav_key == key
            button.configure(
                fg_color=theme.PRIMARY if selected else "transparent",
                hover_color=theme.PRIMARY_HOVER if selected else theme.SOFT_PURPLE,
                text_color=theme.TEXT_ON_PRIMARY if selected else theme.TEXT_SECONDARY,
            )

    def _set_view(self, view_factory: Callable[[ctk.CTkFrame], ctk.CTkFrame]) -> ctk.CTkFrame | None:
        self._view_request_id += 1
        if self.content is None:
            self._build_shell()
        assert self.content is not None
        # Keep the old view on screen while the replacement is built; swapping
        # only when the new view is ready avoids the blank-content flash, and
        # deferred destruction avoids a long teardown freeze.
        old_children = list(self.content.winfo_children())
        try:
            start = time.perf_counter()
            view = view_factory(self.content)
            PERF_LOGGER.info("View build %s completed in %.3fs", type(view).__name__, time.perf_counter() - start)
            if _debug_enabled():
                print(f"[TIMING] build {type(view).__name__}: {time.perf_counter() - start:.3f}s")
            if not view.winfo_exists():
                raise RuntimeError("The requested view was destroyed before it could be shown.")
            view.grid(row=0, column=0, sticky="nsew")
            for child in old_children:
                defer_destroy(child)
            return view
        except Exception as exc:
            log_exception(self.root_dir / "diagnostics" / "python_view_error.log", exc)
            clear_frame(self.content)
            error_frame = ctk.CTkFrame(self.content, fg_color="transparent")
            error_frame.grid(row=0, column=0, sticky="nsew", padx=24, pady=24)
            ctk.CTkLabel(
                error_frame,
                text="This screen could not be opened.",
                font=ctk.CTkFont(size=24, weight="bold"),
                anchor="w",
            ).grid(row=0, column=0, sticky="ew", pady=(0, 8))
            ctk.CTkLabel(
                error_frame,
                text="A diagnostic log was saved to diagnostics/python_view_error.log.",
                text_color=theme.WARNING,
                anchor="w",
                wraplength=780,
                justify="left",
            ).grid(row=1, column=0, sticky="ew")
            if os.environ.get(DEBUG_ENV_VAR) == "1" or os.environ.get(LEGACY_DEBUG_ENV_VAR) == "1":
                raise
            return None

    def _show_loading_view(self, message: str) -> None:
        if self.content is None:
            self._build_shell()
        assert self.content is not None
        old_children = list(self.content.winfo_children())
        loading = ctk.CTkFrame(self.content, fg_color="transparent")
        loading.grid(row=0, column=0, sticky="nsew", padx=theme.PAD_LG, pady=theme.PAD_LG)
        loading.grid_columnconfigure(0, weight=1)
        loading.grid_rowconfigure(0, weight=1)
        card = ctk.CTkFrame(
            loading,
            fg_color=theme.CARD_BG,
            border_color=theme.BORDER,
            border_width=1,
            corner_radius=theme.RADIUS_LG,
        )
        card.grid(row=0, column=0, sticky="ew", padx=theme.PAD_XL, pady=theme.PAD_XL)
        card.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            card,
            text=message,
            text_color=theme.TEXT_PRIMARY,
            font=theme.font(theme.FONT_HEADING, "bold"),
            anchor="w",
        ).grid(row=0, column=0, sticky="ew", padx=theme.PAD_LG, pady=(theme.PAD_LG, 2))
        ctk.CTkLabel(
            card,
            text="Loading local data...",
            text_color=theme.TEXT_SECONDARY,
            anchor="w",
        ).grid(row=1, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_LG))
        for child in old_children:
            defer_destroy(child)

    def _set_view_after_loading(
        self,
        message: str,
        view_factory: Callable[[ctk.CTkFrame], ctk.CTkFrame],
    ) -> None:
        self._view_request_id += 1
        request_id = self._view_request_id
        self._show_loading_view(message)

        def build_if_current() -> None:
            if request_id == self._view_request_id:
                self._set_view(view_factory)

        self.after(30, build_if_current)

    def show_dashboard(self) -> None:
        self._set_active_nav("home")
        self._set_view(lambda parent: DashboardView(parent, self, self.course, self.progress))

    def show_learn(self) -> None:
        unit = get_next_recommended_unit(self.course, self.progress)
        if not unit:
            messagebox.showerror(APP_NAME, "No playable units are loaded.")
            return
        self.show_unit(unit.id)

    def show_unit(self, unit_id: str) -> None:
        self._set_active_nav("learn")
        unit = self.course.find_unit(unit_id)
        if not unit:
            messagebox.showerror(APP_NAME, f"Unknown unit: {unit_id}")
            return
        if not unit_is_openable(self.course, self.progress, unit):
            messagebox.showinfo("Unit Locked", "This unit is locked. Pass the previous unit test to unlock it.")
            return
        self._set_view_after_loading("Opening unit...", lambda parent: UnitView(parent, self, unit, self.progress))

    def show_lesson(self, unit_id: str, lesson_id: str) -> None:
        self._set_active_nav("learn")
        unit = self.course.find_unit(unit_id)
        lesson = self.course.find_lesson(unit_id, lesson_id)
        if not unit or not lesson:
            messagebox.showerror(APP_NAME, "The requested lesson could not be found.")
            return
        if not unit_is_openable(self.course, self.progress, unit):
            messagebox.showinfo("Unit Locked", "This unit is locked. Pass the previous unit test to unlock it.")
            return
        if not self.progress.lesson_unlocked(unit, lesson):
            messagebox.showinfo("Lesson Unavailable", "This lesson is unavailable.")
            return
        self._set_view_after_loading(
            "Opening lesson...",
            lambda parent: LessonView(parent, self, unit, lesson, self.progress, self.scoring, self.grader),
        )

    def show_unit_test(self, unit_id: str) -> None:
        self._set_active_nav("learn")
        unit = self.course.find_unit(unit_id)
        if not unit:
            messagebox.showerror(APP_NAME, f"Unknown unit: {unit_id}")
            return
        if not unit_is_openable(self.course, self.progress, unit):
            messagebox.showinfo("Unit Locked", "This unit is locked. Pass the previous unit test to unlock it.")
            return
        if not self.progress.unit_test_unlocked(unit):
            messagebox.showinfo("Unit Test Locked", "Complete Lessons 1-7 to unlock the Unit Test.")
        self._set_view_after_loading(
            "Opening unit test...",
            lambda parent: UnitTestView(parent, self, unit, self.progress, self.scoring, self.grader),
        )

    def show_translation(self, unit_id: str | None = None) -> None:
        self._set_active_nav("translation")
        self._set_view(
            lambda parent: TranslationTilePracticeView(
                parent,
                self,
                self.course,
                self.progress,
                self.translation_tiles,
                initial_unit_id=unit_id,
            )
        )

    def show_translation_tiles(self, unit_id: str | None = None) -> None:
        self.show_translation(unit_id)

    def show_ai_chat(self) -> None:
        self._set_active_nav("ai_chat")
        self._set_view(lambda parent: AIChatView(parent, self, self.chat_service))

    def show_vocabulary(self) -> None:
        self._set_active_nav("vocabulary")
        self._set_view(lambda parent: ReviewView(parent, self, self.progress))

    def show_review(self) -> None:
        self.show_vocabulary()

    def add_dictionary_lookup_to_srs(self, result: DictionaryLookupResult) -> str:
        card, created = self.progress.srs.add_dictionary_lookup_card(result)
        word = str(card.get("front") or result.surface_form or result.lemma).strip()
        if created:
            return f"Added {word} to Vocabulary SRS."
        return f"{word} is already in Vocabulary SRS."

    def show_verb_conjugation(self) -> None:
        self._set_active_nav("verb_conjugation")
        self._set_view(lambda parent: VerbPracticeView(parent))

    def show_case_endings(self) -> None:
        self._set_active_nav("case_endings")
        self._set_view(lambda parent: CasePracticeView(parent))

    def show_unit_data(self) -> None:
        self._set_active_nav("unit_data")
        self._set_view(lambda parent: UnitDataLookupView(parent, self, self.course, self.root_dir))

    def show_grammar(self) -> None:
        self._set_active_nav("learn")
        self._set_view(lambda parent: GrammarLibraryView(parent, self, self.course, self.progress))

    def show_statistics(self) -> None:
        self._set_active_nav("statistics")
        self._set_view(lambda parent: StatisticsView(parent, self.course, self.progress))

    def show_progress(self) -> None:
        self.show_statistics()

    def show_textbook(self) -> None:
        self._set_active_nav("textbook")
        self._set_view(lambda parent: TextbookView(parent, self))

    def show_import(self) -> None:
        self._set_active_nav("import")
        self._set_view(lambda parent: ImportUnitView(parent, self))

    def show_settings(self) -> None:
        self._set_active_nav("settings")
        self._set_view(lambda parent: SettingsView(parent, self, self.settings, self.progress))

    def play_text(self, text: str, cache_key: str = "", speed: float = 1.0) -> None:
        self.play_text_async(text, cache_key, speed=speed)

    def stop_audio(self, on_status: Callable[[str], None] | None = None) -> None:
        self.playback.cancel_pending()
        self.playback.stop()
        if on_status:
            self.after(0, lambda: on_status("Stopped."))

    def _audio_error_message(self, exc: Exception) -> str:
        details = str(exc)
        lower = details.lower()
        if "edge-tts is not installed" in lower or "install requirements" in lower or "install pygame" in lower:
            return (
                "Audio playback is not available. Install audio features from "
                "Setup_Full_NyelvKert.bat or Install_Audio_Features.bat."
            )
        if (
            "online hungarian tts is unavailable" in lower
            or "cannot connect" in lower
            or "getaddrinfo" in lower
            or "speech.platform.bing.com" in lower
        ):
            return "Online Hungarian TTS is unavailable right now. Check your internet connection and try again."
        if "playback is unavailable" in lower:
            return (
                "Audio playback is not available. Install audio features from "
                "Setup_Full_NyelvKert.bat or Install_Audio_Features.bat."
            )
        return "Audio unavailable. Check diagnostics for details."

    def _should_show_audio_warning(self, exc: Exception) -> bool:
        lower = str(exc).lower()
        return not (
            "online hungarian tts is unavailable" in lower
            or "cannot connect" in lower
            or "getaddrinfo" in lower
            or "speech.platform.bing.com" in lower
        )

    def play_text_async(
        self,
        text: str,
        cache_key: str = "",
        speed: float = 1.0,
        on_status: Callable[[str], None] | None = None,
        on_done: Callable[[], None] | None = None,
    ) -> None:
        voice = self.settings.get("tts_voice", "hu-HU-NoemiNeural")
        request_id = self.playback.begin_request()
        try:
            speed_value = float(speed)
        except (TypeError, ValueError):
            speed_value = 1.0
        speed_label = f"{speed_value:.2f}x"

        def update_status(message: str) -> None:
            if on_status:
                self.after(0, lambda: on_status(message))

        def finish() -> None:
            if on_done:
                self.after(0, on_done)

        def worker() -> None:
            overall_start = time.perf_counter()
            try:
                update_status("Generating audio...")
                tts_start = time.perf_counter()
                path = self.tts.generate_tts_audio(text, voice=voice, cache_key=cache_key, speed=speed_value)
                PERF_LOGGER.info("TTS generation for cache key '%s' completed in %.3fs", cache_key or "inline", time.perf_counter() - tts_start)
                if not self.playback.is_current_request(request_id):
                    update_status("Canceled.")
                    return
                update_status(f"Playing at {speed_label} speed...")
                self.playback.play(path)
                while self.playback.is_current_request(request_id) and self.playback.is_playing():
                    time.sleep(0.1)
                if self.playback.is_current_request(request_id):
                    update_status("Playback complete.")
                else:
                    self.playback.stop()
                    update_status("Stopped.")
            except Exception as exc:
                log_exception(self.root_dir / "diagnostics" / "last_audio_error.log", exc)
                message = self._audio_error_message(exc)
                update_status(message)
                if self._should_show_audio_warning(exc):
                    self.after(0, lambda: messagebox.showwarning("Audio", message))
            finally:
                PERF_LOGGER.info("Audio request for cache key '%s' finished in %.3fs", cache_key or "inline", time.perf_counter() - overall_start)
                finish()

        threading.Thread(target=worker, daemon=True).start()

    def play_text_blocking(self, text: str, cache_key: str = "", speed: float = 1.0) -> None:
        try:
            voice = self.settings.get("tts_voice", "hu-HU-NoemiNeural")
            path = self.tts.generate_tts_audio(text, voice=voice, cache_key=cache_key, speed=speed)
            self.playback.play(path)
        except Exception as exc:
            log_exception(self.root_dir / "diagnostics" / "last_audio_error.log", exc)
            message = self._audio_error_message(exc)
            if self._should_show_audio_warning(exc):
                messagebox.showwarning("Audio", message)


def run_app() -> None:
    app = NyelvKertApp()
    app.mainloop()
