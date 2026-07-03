from __future__ import annotations

import customtkinter as ctk
from tkinter import messagebox, simpledialog

from app.core.course_content import clear_course_content
from app.core.maintenance import clear_maintenance_files, format_bytes
from app.ai.gemini_provider import DEFAULT_GEMINI_MODEL, GeminiProvider
from app.ai.groq_provider import DEFAULT_GROQ_FALLBACK_MODEL, DEFAULT_GROQ_MODEL, GroqProvider
from app.core.diagnostics import create_diagnostic_report, import_status
from app.core.progress_service import ProgressService
from app.gui import theme
from app.gui.background_tasks import run_background_task
from app.gui.components import AppCard, DangerButton, PillBadge, PrimaryButton, SecondaryButton
from app.gui.widgets import ViewFrame
from app.storage.settings_store import SettingsStore


class SettingsView(ViewFrame):
    def __init__(self, master, app, settings: SettingsStore, progress: ProgressService):
        super().__init__(master)
        self.app = app
        self.settings = settings
        self.progress = progress
        self.remove_srs_cards_with_content = ctk.BooleanVar(value=False)
        self.render()

    def render(self) -> None:
        scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        scroll.grid(row=0, column=0, sticky="nsew", padx=theme.PAD_LG, pady=theme.PAD_LG)
        scroll.grid_columnconfigure((0, 1), weight=1)
        self.grid_rowconfigure(0, weight=1)

        ctk.CTkLabel(
            scroll,
            text="Settings",
            text_color=theme.TEXT_PRIMARY,
            font=theme.font(30, "bold"),
            anchor="w",
        ).grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, theme.PAD_MD))

        self._appearance_card(scroll).grid(row=1, column=0, columnspan=2, sticky="nsew", pady=theme.PAD_SM)
        self._ai_card(scroll).grid(row=2, column=0, sticky="nsew", padx=(0, theme.PAD_SM), pady=theme.PAD_SM)
        self._audio_card(scroll).grid(row=2, column=1, sticky="nsew", padx=(theme.PAD_SM, 0), pady=theme.PAD_SM)
        self._diagnostics_card(scroll).grid(row=3, column=0, sticky="nsew", padx=(0, theme.PAD_SM), pady=theme.PAD_SM)
        self._data_card(scroll).grid(row=3, column=1, sticky="nsew", padx=(theme.PAD_SM, 0), pady=theme.PAD_SM)
        self._maintenance_card(scroll).grid(row=4, column=0, columnspan=2, sticky="nsew", pady=theme.PAD_SM)

    def _appearance_card(self, parent):
        card = AppCard(parent, title="Appearance", subtitle="Choose the color mode for NyelvKert.")
        card.grid_columnconfigure(1, weight=1)
        current = theme.normalized_appearance_mode(self.settings.get("appearance_mode", theme.DEFAULT_APPEARANCE_MODE))
        mode = ctk.StringVar(value="Dark" if current == "dark" else "Light")
        ctk.CTkLabel(card, text="Theme", text_color=theme.TEXT_SECONDARY, anchor="w").grid(
            row=2, column=0, sticky="w", padx=theme.PAD_LG, pady=(0, theme.PAD_LG)
        )

        def apply_mode(value: str) -> None:
            selected = "dark" if value.lower() == "dark" else "light"
            self.app.apply_appearance_mode(selected)

        ctk.CTkSegmentedButton(
            card,
            values=["Light", "Dark"],
            variable=mode,
            command=apply_mode,
            height=theme.BUTTON_HEIGHT,
            corner_radius=theme.RADIUS_MD,
            border_width=1,
            fg_color=theme.SOFT_GRAY,
            selected_color=theme.PRIMARY,
            selected_hover_color=theme.PRIMARY_HOVER,
            unselected_color=theme.CARD_BG,
            unselected_hover_color=theme.SOFT_PURPLE,
            text_color=theme.TEXT_PRIMARY,
        ).grid(row=2, column=1, sticky="w", padx=theme.PAD_LG, pady=(0, theme.PAD_LG))
        return card

    def _ai_card(self, parent):
        card = AppCard(parent, title="AI Provider", subtitle="Optional chat practice and writing feedback with your own key.")
        card.grid_columnconfigure(1, weight=1)
        provider = ctk.StringVar(value=self.settings.get("ai_provider", "groq"))
        gemini_model = ctk.StringVar(value=self.settings.get("gemini_model", DEFAULT_GEMINI_MODEL))
        groq_model = ctk.StringVar(value=self.settings.get("groq_model", DEFAULT_GROQ_MODEL))
        groq_fallback_model = ctk.StringVar(
            value=self.settings.get("groq_fallback_model", DEFAULT_GROQ_FALLBACK_MODEL)
        )
        key = ctk.CTkEntry(card, show="*", placeholder_text="Paste API key")
        ctk.CTkLabel(card, text="Provider", text_color=theme.TEXT_SECONDARY, anchor="w").grid(
            row=2, column=0, sticky="w", padx=theme.PAD_LG, pady=(0, theme.PAD_SM)
        )
        ctk.CTkOptionMenu(card, values=["none", "groq", "openai", "gemini"], variable=provider).grid(
            row=2, column=1, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM)
        )
        ctk.CTkLabel(card, text="Groq model", text_color=theme.TEXT_SECONDARY, anchor="w").grid(
            row=3, column=0, sticky="w", padx=theme.PAD_LG, pady=(0, theme.PAD_SM)
        )
        ctk.CTkEntry(card, textvariable=groq_model, placeholder_text=DEFAULT_GROQ_MODEL).grid(
            row=3, column=1, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM)
        )
        ctk.CTkLabel(card, text="Groq fallback", text_color=theme.TEXT_SECONDARY, anchor="w").grid(
            row=4, column=0, sticky="w", padx=theme.PAD_LG, pady=(0, theme.PAD_SM)
        )
        ctk.CTkEntry(card, textvariable=groq_fallback_model, placeholder_text=DEFAULT_GROQ_FALLBACK_MODEL).grid(
            row=4, column=1, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM)
        )
        ctk.CTkLabel(card, text="Gemini model", text_color=theme.TEXT_SECONDARY, anchor="w").grid(
            row=5, column=0, sticky="w", padx=theme.PAD_LG, pady=(0, theme.PAD_SM)
        )
        ctk.CTkEntry(card, textvariable=gemini_model, placeholder_text=DEFAULT_GEMINI_MODEL).grid(
            row=5, column=1, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM)
        )
        ctk.CTkLabel(card, text="API key", text_color=theme.TEXT_SECONDARY, anchor="w").grid(
            row=6, column=0, sticky="w", padx=theme.PAD_LG, pady=(0, theme.PAD_SM)
        )
        key.grid(row=6, column=1, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))
        configured = provider.get() != "none" and bool(self.settings.get_api_key(provider.get()))
        PillBadge(card, "Configured" if configured else "Not configured", "complete" if configured else "neutral").grid(
            row=7, column=0, sticky="w", padx=theme.PAD_LG, pady=(0, theme.PAD_MD)
        )
        note = "Stored with OS keyring." if self.settings.keyring_available else "Fallback secret file under data/."
        ctk.CTkLabel(card, text=note, text_color=theme.TEXT_SECONDARY, anchor="w").grid(
            row=7, column=1, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_MD)
        )
        ctk.CTkLabel(
            card,
            text="Your API key is stored locally. It is not included in the project files.",
            text_color=theme.TEXT_SECONDARY,
            anchor="w",
            wraplength=520,
            justify="left",
        ).grid(row=8, column=0, columnspan=2, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_MD))

        def save_key() -> None:
            self.settings.set("ai_provider", provider.get())
            self.settings.set("gemini_model", gemini_model.get().strip() or DEFAULT_GEMINI_MODEL)
            self.settings.set("groq_model", groq_model.get().strip() or DEFAULT_GROQ_MODEL)
            self.settings.set("groq_fallback_model", groq_fallback_model.get().strip() or DEFAULT_GROQ_FALLBACK_MODEL)
            if key.get().strip() and provider.get() != "none":
                self.settings.set_api_key(provider.get(), key.get().strip())
            self.app.refresh_services()
            messagebox.showinfo("Settings", "AI settings updated.")

        def remove_key() -> None:
            self.settings.remove_api_key(provider.get())
            key.delete(0, "end")
            self.app.refresh_services()
            messagebox.showinfo("Settings", "API key removed.")

        def test_provider() -> None:
            provider_name = provider.get()
            if provider_name not in {"groq", "gemini"}:
                messagebox.showinfo("AI Provider", "Connection testing is available for Groq and Gemini.")
                return
            api_key = key.get().strip() or self.settings.get_api_key(provider_name)
            if provider_name == "groq":
                tester = GroqProvider(
                    api_key=api_key,
                    model=groq_model.get().strip() or DEFAULT_GROQ_MODEL,
                    fallback_model=groq_fallback_model.get().strip() or DEFAULT_GROQ_FALLBACK_MODEL,
                )
                log_name = "last_groq_error.log"
                dialog_title = "Groq"
            else:
                tester = GeminiProvider(
                    api_key=api_key,
                    model=gemini_model.get().strip() or DEFAULT_GEMINI_MODEL,
                )
                log_name = "last_gemini_error.log"
                dialog_title = "Gemini"
            test_button.configure(state="disabled", text="Testing...")

            def work() -> tuple[bool, str]:
                ok, message = tester.test_connection()
                if not ok:
                    self._write_safe_log(log_name, message)
                return ok, message

            def finish(result: tuple[bool, str]) -> None:
                _ok, message = result
                test_button.configure(state="normal", text="Test Provider")
                messagebox.showinfo(dialog_title, message)

            def fail(exc: BaseException) -> None:
                test_button.configure(state="normal", text="Test Provider")
                message = f"Connection test failed: {exc.__class__.__name__}."
                self._write_safe_log(log_name, message)
                messagebox.showinfo(dialog_title, message)

            run_background_task(
                self,
                f"{provider_name} provider connection test",
                work,
                finish,
                on_error=fail,
                disabled_widgets=[test_button],
            )

        buttons = ctk.CTkFrame(card, fg_color="transparent")
        buttons.grid(row=9, column=0, columnspan=2, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_LG))
        buttons.grid_columnconfigure((0, 1, 2), weight=1)
        PrimaryButton(buttons, "Save", command=save_key).grid(row=0, column=0, sticky="ew", padx=(0, theme.PAD_SM))
        SecondaryButton(buttons, "Remove Key", command=remove_key).grid(row=0, column=1, sticky="ew", padx=theme.PAD_SM)
        test_button = SecondaryButton(buttons, "Test Provider", command=test_provider)
        test_button.grid(row=0, column=2, sticky="ew", padx=(theme.PAD_SM, 0))
        return card

    def _audio_card(self, parent):
        card = AppCard(parent, title="Audio & Speech", subtitle="Optional local listening and speaking tools.")
        card.grid_columnconfigure(1, weight=1)
        voice = ctk.StringVar(value=self.settings.get("tts_voice", "hu-HU-NoemiNeural"))
        whisper = ctk.StringVar(value=self.settings.get("whisper_model_size", "tiny"))
        self._option(card, 2, "TTS voice", ["hu-HU-NoemiNeural", "hu-HU-TamasNeural"], voice)
        self._option(card, 3, "Whisper", ["tiny", "base", "small"], whisper)

        def save_audio() -> None:
            self.settings.set("tts_voice", voice.get())
            self.settings.set("whisper_model_size", whisper.get())
            self.app.refresh_services()
            messagebox.showinfo("Settings", "Audio settings updated.")

        SecondaryButton(card, "Save Audio Settings", command=save_audio).grid(
            row=4, column=0, columnspan=2, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_MD)
        )
        statuses = [
            ("edge-tts", import_status("edge_tts")),
            ("pygame playback", import_status("pygame")),
            ("Playback backend", self.app.playback.status_message()),
            ("sounddevice", import_status("sounddevice")),
            ("soundfile", import_status("soundfile")),
            ("faster-whisper", import_status("faster_whisper")),
        ]
        for row, (label, status) in enumerate(statuses, start=5):
            available = "available" in status.lower() or "ready" in status.lower()
            line = ctk.CTkFrame(card, fg_color="transparent")
            line.grid(row=row, column=0, columnspan=2, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))
            line.grid_columnconfigure(0, weight=1)
            ctk.CTkLabel(line, text=label, text_color=theme.TEXT_PRIMARY, anchor="w").grid(row=0, column=0, sticky="ew")
            PillBadge(line, "Ready" if available else "Setup needed", "complete" if available else "needs_practice").grid(row=0, column=1)
        ctk.CTkLabel(
            card,
            text="Use Install_Audio_Features.bat for full speech support.",
            text_color=theme.TEXT_SECONDARY,
            anchor="w",
            wraplength=520,
            justify="left",
        ).grid(row=11, column=0, columnspan=2, sticky="ew", padx=theme.PAD_LG, pady=(theme.PAD_SM, theme.PAD_LG))
        return card

    def _diagnostics_card(self, parent):
        card = AppCard(parent, title="Diagnostics", subtitle="Create a safe report when something fails.")
        PrimaryButton(card, "Create Diagnostic Report", command=self._create_diagnostic_report).grid(
            row=2, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_LG)
        )
        return card

    def _data_card(self, parent):
        card = AppCard(parent, title="Data", subtitle="Progress, course content, settings, and API keys are managed separately.")
        DangerButton(card, "Reset Local Progress", command=self._reset).grid(
            row=2, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM)
        )
        ctk.CTkLabel(
            card,
            text="Clear Progress removes learning progress and review scheduling. It does not remove imported curriculum files.",
            text_color=theme.TEXT_SECONDARY,
            anchor="w",
            wraplength=500,
            justify="left",
        ).grid(row=3, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_MD))
        self.remove_srs_cards_with_content = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(
            card,
            text="Also remove SRS cards generated from cleared units",
            variable=self.remove_srs_cards_with_content,
            text_color=theme.TEXT_SECONDARY,
            fg_color=theme.PRIMARY,
            hover_color=theme.PRIMARY_HOVER,
        ).grid(row=4, column=0, sticky="w", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))
        DangerButton(card, "Clear Course Content", command=self._clear_course_content).grid(
            row=5, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM)
        )
        ctk.CTkLabel(
            card,
            text="Clear Course Content removes all local playable units, creates a backup, keeps the spine, and keeps API keys/settings.",
            text_color=theme.TEXT_SECONDARY,
            anchor="w",
            wraplength=500,
            justify="left",
        ).grid(
            row=6,
            column=0,
            sticky="ew",
            padx=theme.PAD_LG,
            pady=(0, theme.PAD_MD),
        )
        DangerButton(card, "Clear All SRS Cards", command=self._clear_all_srs_cards).grid(
            row=7, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM)
        )
        ctk.CTkLabel(
            card,
            text="Clear All SRS Cards removes every vocabulary review card, whether it came from course content or was added manually. Course units, the spine, API keys, and settings are kept.",
            text_color=theme.TEXT_SECONDARY,
            anchor="w",
            wraplength=500,
            justify="left",
        ).grid(
            row=8,
            column=0,
            sticky="ew",
            padx=theme.PAD_LG,
            pady=(0, theme.PAD_LG),
        )
        return card

    def _maintenance_card(self, parent):
        card = AppCard(parent, title="Maintenance", subtitle="Clear generated files while keeping progress and settings.")
        card.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            card,
            text=(
                "Clears generated audio cache, diagnostics logs, Python/test caches, and old curriculum backups. "
                "Recent curriculum backup files are kept."
            ),
            text_color=theme.TEXT_SECONDARY,
            anchor="w",
            wraplength=880,
            justify="left",
        ).grid(row=2, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_MD))
        SecondaryButton(card, "Clear Cache & Old Backups", command=self._clear_maintenance_files).grid(
            row=3,
            column=0,
            sticky="ew",
            padx=theme.PAD_LG,
            pady=(0, theme.PAD_LG),
        )
        return card

    def _option(self, parent, row: int, label: str, values: list[str], variable: ctk.StringVar) -> None:
        ctk.CTkLabel(parent, text=label, text_color=theme.TEXT_SECONDARY, anchor="w").grid(
            row=row, column=0, sticky="w", padx=theme.PAD_LG, pady=(0, theme.PAD_SM)
        )
        ctk.CTkOptionMenu(parent, values=values, variable=variable).grid(
            row=row, column=1, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM)
        )

    def _reset(self) -> None:
        if messagebox.askyesno("Reset progress", "Reset all local progress and review scheduling?"):
            self.progress.reset_progress()
            self.app.show_dashboard()

    def _clear_course_content(self) -> None:
        proceed = messagebox.askyesno(
            "Clear Course Content",
            "This removes imported course units from the local curriculum. Your progress reset is separate. Continue?",
        )
        if not proceed:
            return
        typed = simpledialog.askstring("Clear Course Content", "Type CLEAR CONTENT to continue:")
        if typed != "CLEAR CONTENT":
            messagebox.showinfo("Clear Course Content", "Course content was not changed.")
            return
        try:
            result = clear_course_content(
                self.app.root_dir / "curriculum" / "hungarian.json",
                self.app.root_dir / "backups" / "curriculum",
            )
            removed_srs = 0
            if self.remove_srs_cards_with_content.get() and result.removed_unit_ids:
                removed_srs = self.progress.srs.soft_delete_unit_cards(result.removed_unit_ids)
            self.app.reload_curriculum_after_import()
            srs_sentence = (
                f"Soft-deleted {removed_srs} SRS card(s) from cleared units."
                if removed_srs
                else "SRS cards were kept."
            )
            message = (
                f"Removed {len(result.removed_unit_ids)} imported unit(s).\n"
                f"Backup created:\n{result.backup_path}\n\n"
                f"The course spine, API keys, and settings were kept. {srs_sentence}"
            )
            messagebox.showinfo("Clear Course Content", message)
            self.app.show_dashboard()
        except Exception as exc:
            messagebox.showerror("Clear Course Content", f"Could not clear course content:\n{exc}")

    def _clear_all_srs_cards(self) -> None:
        active = self.progress.srs.count_active_cards()
        if not active:
            messagebox.showinfo("Clear All SRS Cards", "There are no SRS cards to remove.")
            return
        proceed = messagebox.askyesno(
            "Clear All SRS Cards",
            (
                f"This removes all {active} SRS review card(s), including cards generated from "
                "course content and cards you added manually. This cannot be undone from the app. Continue?"
            ),
        )
        if not proceed:
            return
        typed = simpledialog.askstring("Clear All SRS Cards", "Type CLEAR CARDS to continue:")
        if typed != "CLEAR CARDS":
            messagebox.showinfo("Clear All SRS Cards", "SRS cards were not changed.")
            return
        try:
            removed = self.progress.srs.soft_delete_all_cards()
            messagebox.showinfo(
                "Clear All SRS Cards",
                f"Removed {removed} SRS card(s). Course units, the spine, API keys, and settings were kept.",
            )
        except Exception as exc:
            messagebox.showerror("Clear All SRS Cards", f"Could not clear SRS cards:\n{exc}")

    def _create_diagnostic_report(self) -> None:
        try:
            report = create_diagnostic_report(self.app.root_dir)
            messagebox.showinfo(
                "Diagnostic Report",
                f"Diagnostic report created:\n{report}\n\nSend diagnostics/latest_diagnostic_report.txt when reporting a bug.",
            )
        except Exception as exc:
            messagebox.showerror("Diagnostic Report", f"Could not create diagnostic report:\n{exc}")

    def _clear_maintenance_files(self) -> None:
        proceed = messagebox.askyesno(
            "Clear Cache & Old Backups",
            (
                "Clear generated audio cache, diagnostics logs, Python/test caches, and old curriculum backups?\n\n"
                "Recent curriculum backups, progress, API keys, settings, and current curriculum stay untouched."
            ),
        )
        if not proceed:
            return
        try:
            result = clear_maintenance_files(self.app.root_dir)
            if result.ok:
                message = (
                    f"Deleted {result.deleted_items} item(s), including {result.deleted_files} file(s) "
                    f"and {result.deleted_dirs} folder(s).\n"
                    f"Freed about {format_bytes(result.deleted_bytes)}.\n"
                    f"Kept {result.kept_backup_files} recent curriculum backup file(s)."
                )
                if result.skipped_paths:
                    message += f"\nSkipped {len(result.skipped_paths)} path(s) that were outside the safe cleanup scope."
                messagebox.showinfo("Clear Cache & Old Backups", message)
                return
            messagebox.showerror(
                "Clear Cache & Old Backups",
                "Some generated files could not be cleared:\n" + "\n".join(result.errors[:8]),
            )
        except Exception as exc:
            messagebox.showerror("Clear Cache & Old Backups", f"Could not clear generated files:\n{exc}")

    def _write_safe_log(self, filename: str, message: str) -> None:
        path = self.app.root_dir / "diagnostics" / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(message, encoding="utf-8")
