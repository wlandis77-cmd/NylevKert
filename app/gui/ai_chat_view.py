from __future__ import annotations

import queue
import threading
import time
import logging

import customtkinter as ctk

from app.ai.chat import AIChatService
from app.ai.provider_base import ChatResult, ChatTurn
from app.gui import theme
from app.gui.accented_input_helper import attach_accent_selector
from app.gui.components import PillBadge, PrimaryButton, SecondaryButton
from app.gui.widgets import ViewFrame, clear_frame


CHAT_RESPONSE_TIMEOUT_SECONDS = 60
PERF_LOGGER = logging.getLogger("nyelvkert.performance")


class AIChatView(ViewFrame):
    def __init__(self, master, app, service: AIChatService | None = None) -> None:
        super().__init__(master)
        self.app = app
        app_service = getattr(app, "chat_service", None)
        self.service = service or app_service or AIChatService(app.settings)
        self.messages: list[ChatTurn] = []
        self.mode_var = ctk.StringVar(value="Chat")
        self.status_var = ctk.StringVar(value=self._provider_status_text())
        self.transcript: ctk.CTkTextbox | None = None
        self.input_box: ctk.CTkTextbox | None = None
        self.send_button: ctk.CTkButton | None = None
        self.response_queue: queue.Queue[tuple[int, ChatResult]] = queue.Queue()
        self.waiting = False
        self.request_id = 0
        self.request_started_at = 0.0
        self.render()

    def render(self) -> None:
        clear_frame(self)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        self._render_topbar()

        self.transcript = ctk.CTkTextbox(
            self,
            fg_color=theme.CARD_BG,
            border_color=theme.BORDER,
            border_width=1,
            corner_radius=theme.RADIUS_LG,
            text_color=theme.TEXT_PRIMARY,
            font=theme.font(theme.FONT_BODY),
            wrap="word",
            padx=theme.PAD_LG,
            pady=theme.PAD_LG,
        )
        self.transcript.grid(row=1, column=0, sticky="nsew", padx=theme.PAD_XL, pady=(0, theme.PAD_MD))
        self.transcript.configure(state="disabled")

        self._render_composer()
        self._reset_transcript()

    def _render_topbar(self) -> None:
        topbar = ctk.CTkFrame(self, fg_color="transparent")
        topbar.grid(row=0, column=0, sticky="ew", padx=theme.PAD_XL, pady=(theme.PAD_LG, theme.PAD_MD))
        topbar.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            topbar,
            text="AI Chat",
            text_color=theme.TEXT_PRIMARY,
            font=theme.font(theme.FONT_TITLE, "bold"),
            anchor="w",
        ).grid(row=0, column=0, sticky="w", padx=(0, theme.PAD_LG))

        status = "complete" if self.service.is_configured() else "neutral"
        PillBadge(topbar, self._provider_badge_text(), status).grid(row=0, column=1, sticky="w")

        mode = ctk.CTkSegmentedButton(
            topbar,
            values=["Chat", "Task", "Correction"],
            variable=self.mode_var,
            height=theme.BUTTON_HEIGHT,
            corner_radius=theme.RADIUS_MD,
            border_width=1,
            fg_color=theme.SOFT_GRAY,
            selected_color=theme.PRIMARY,
            selected_hover_color=theme.PRIMARY_HOVER,
            unselected_color=theme.CARD_BG,
            unselected_hover_color=theme.SOFT_PURPLE,
            text_color=theme.TEXT_PRIMARY,
        )
        mode.grid(row=0, column=2, sticky="e", padx=theme.PAD_SM)
        SecondaryButton(topbar, "Settings", command=self.app.show_settings, width=118).grid(
            row=0, column=3, sticky="e", padx=(theme.PAD_SM, 0)
        )

    def _render_composer(self) -> None:
        composer = ctk.CTkFrame(
            self,
            fg_color=theme.CARD_BG,
            border_color=theme.BORDER,
            border_width=1,
            corner_radius=theme.RADIUS_LG,
        )
        composer.grid(row=2, column=0, sticky="ew", padx=theme.PAD_XL, pady=(0, theme.PAD_XL))
        composer.grid_columnconfigure(0, weight=1)

        self.input_box = ctk.CTkTextbox(
            composer,
            height=92,
            fg_color=theme.PANEL_BG,
            border_color=theme.BORDER,
            border_width=1,
            corner_radius=theme.RADIUS_MD,
            text_color=theme.TEXT_PRIMARY,
            font=theme.font(theme.FONT_BODY_LARGE),
            wrap="word",
        )
        self.input_box.grid(row=0, column=0, sticky="ew", padx=theme.PAD_LG, pady=(theme.PAD_LG, theme.PAD_SM))
        self.input_box.bind("<Control-Return>", self._send_from_shortcut)
        attach_accent_selector(
            composer,
            self.input_box,
            1,
            padx=theme.PAD_LG,
            pady=(0, theme.PAD_MD),
            sticky="w",
        )

        actions = ctk.CTkFrame(composer, fg_color="transparent")
        actions.grid(row=0, column=1, rowspan=2, sticky="ns", padx=(0, theme.PAD_LG), pady=theme.PAD_LG)
        actions.grid_rowconfigure((0, 1), weight=1)
        SecondaryButton(actions, "New Chat", command=self._reset_transcript, width=132).grid(
            row=0, column=0, sticky="ew", pady=(0, theme.PAD_SM)
        )
        self.send_button = PrimaryButton(actions, "Send", command=self._send_message, width=132)
        self.send_button.grid(row=1, column=0, sticky="ew")

        ctk.CTkLabel(
            composer,
            textvariable=self.status_var,
            text_color=theme.TEXT_SECONDARY,
            font=theme.font(theme.FONT_SMALL),
            anchor="w",
        ).grid(row=2, column=0, columnspan=2, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_LG))

    def _reset_transcript(self) -> None:
        self.request_id += 1
        self.messages = []
        self.waiting = False
        self._drain_response_queue()
        self._set_input_state("normal")
        self._clear_transcript()
        self._append_transcript(
            "NyelvKert AI",
            "Szia. What would you like to practice?",
        )
        self.status_var.set(self._provider_status_text())

    def _send_from_shortcut(self, _event) -> str:
        self._send_message()
        return "break"

    def _send_message(self) -> None:
        if self.waiting or self.input_box is None:
            return
        text = self.input_box.get("1.0", "end").strip()
        if not text:
            return
        self.input_box.delete("1.0", "end")
        user_turn = ChatTurn(role="user", content=text)
        self.messages.append(user_turn)
        self._append_transcript("You", text)
        snapshot = list(self.messages)
        mode = self.mode_var.get()
        try:
            prepared_request = self.service.prepare_send(snapshot, mode=mode)
        except Exception as exc:
            result = ChatResult(
                content="",
                provider="none",
                error=f"AI Chat could not read provider settings: {exc.__class__.__name__}.",
            )
            self._finish_response(result, self.request_id)
            return

        self._set_waiting(True)
        self.request_id += 1
        request_id = self.request_id
        self.request_started_at = time.monotonic()

        self._poll_response_queue(request_id)

        def worker() -> None:
            started = time.perf_counter()
            try:
                result = self.service.send_prepared(prepared_request)
            except Exception as exc:
                result = ChatResult(
                    content="",
                    provider=prepared_request.provider_name,
                    model=prepared_request.provider_model,
                    error=f"AI Chat failed: {exc.__class__.__name__}.",
                )
            PERF_LOGGER.info(
                "AI chat request via %s completed in %.3fs",
                prepared_request.provider_name,
                time.perf_counter() - started,
            )
            self.response_queue.put((request_id, result))

        threading.Thread(target=worker, daemon=True).start()

    def _poll_response_queue(self, request_id: int) -> None:
        if not self.winfo_exists() or request_id != self.request_id:
            return
        while True:
            try:
                queued_request_id, result = self.response_queue.get_nowait()
            except queue.Empty:
                break
            if queued_request_id == request_id:
                self._finish_response(result, request_id)
                return
        if not self.waiting:
            return
        elapsed = time.monotonic() - self.request_started_at
        if elapsed >= CHAT_RESPONSE_TIMEOUT_SECONDS:
            self._finish_response(
                ChatResult(
                    content="",
                    provider="none",
                    error="AI Chat timed out. The provider did not return a response in time; try again or switch providers in Settings.",
                ),
                request_id,
            )
            return
        self.after(100, lambda: self._poll_response_queue(request_id))

    def _finish_response(self, result: ChatResult, request_id: int) -> None:
        if not self.winfo_exists() or request_id != self.request_id:
            return
        self._set_waiting(False)
        if result.content.strip():
            assistant_text = result.content.strip()
            self.messages.append(ChatTurn(role="assistant", content=assistant_text))
            self._append_transcript("NyelvKert AI", assistant_text)
            model = f" using {result.model}" if result.model else ""
            self.status_var.set(f"{self.service.provider_label(result.provider)} replied{model}.")
            return
        message = result.error or "AI Chat is unavailable."
        self._append_transcript("AI Chat", message)
        self.status_var.set(message)

    def _set_waiting(self, waiting: bool) -> None:
        self.waiting = waiting
        self._set_input_state("disabled" if waiting else "normal")
        if self.send_button is not None and self.send_button.winfo_exists():
            self.send_button.configure(state="disabled" if waiting else "normal", text="Thinking..." if waiting else "Send")
        self.status_var.set("Waiting for AI response..." if waiting else self._provider_status_text())

    def _set_input_state(self, state: str) -> None:
        if self.input_box is not None and self.input_box.winfo_exists():
            self.input_box.configure(state=state)

    def _clear_transcript(self) -> None:
        if self.transcript is None:
            return
        self.transcript.configure(state="normal")
        self.transcript.delete("1.0", "end")
        self.transcript.configure(state="disabled")

    def _drain_response_queue(self) -> None:
        while True:
            try:
                self.response_queue.get_nowait()
            except queue.Empty:
                return

    def _append_transcript(self, speaker: str, text: str) -> None:
        if self.transcript is None or not self.transcript.winfo_exists():
            return
        self.transcript.configure(state="normal")
        self.transcript.insert("end", f"{speaker}\n", "speaker")
        self.transcript.insert("end", f"{text.strip()}\n\n")
        self.transcript.configure(state="disabled")
        self.transcript.see("end")

    def _provider_badge_text(self) -> str:
        label = self.service.provider_label()
        return f"{label} Ready" if self.service.is_configured() else f"{label} Not Configured"

    def _provider_status_text(self) -> str:
        provider_name = self.service.selected_provider_name()
        if provider_name not in {"groq", "openai", "gemini"}:
            return "Choose an AI provider in Settings to use AI Chat."
        label = self.service.provider_label(provider_name)
        model = self.service.provider_model(provider_name)
        if self.service.is_configured(provider_name):
            return f"Using {label}{f' / {model}' if model else ''}."
        return f"{label} API key is not configured."
