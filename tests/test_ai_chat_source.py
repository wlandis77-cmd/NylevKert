from pathlib import Path


def test_ai_chat_is_sidebar_destination():
    source = Path("app/gui/app.py").read_text(encoding="utf-8")

    assert '("ai_chat", "AI Chat", self.show_ai_chat)' in source
    assert "def show_ai_chat" in source
    assert "AIChatView" in source


def test_ai_chat_view_uses_accent_selector_and_background_thread():
    source = Path("app/gui/ai_chat_view.py").read_text(encoding="utf-8")

    assert "attach_accent_selector" in source
    assert "threading.Thread" in source
    assert "self.service.prepare_send" in source
    assert "self.service.send_prepared" in source
    assert "queue.Queue" in source
    assert "self.response_queue.put" in source


def test_ai_chat_worker_result_returns_to_ui_thread_when_tk_is_available():
    import time

    import pytest

    ctk = pytest.importorskip("customtkinter")

    from app.ai.provider_base import ChatResult
    from app.gui import theme
    from app.gui.ai_chat_view import AIChatView

    class Prepared:
        provider_name = "groq"
        provider_model = "fake-model"

    class FakeService:
        def selected_provider_name(self):
            return "groq"

        def provider_label(self, provider_name=None):
            return "Groq"

        def provider_model(self, provider_name=None):
            return "fake-model"

        def is_configured(self, provider_name=None):
            return True

        def prepare_send(self, messages, mode="Chat"):
            return Prepared()

        def send_prepared(self, prepared):
            return ChatResult(content="Szia!", provider="groq", model="fake-model")

    class DummyApp:
        chat_service = FakeService()

        def show_settings(self):
            return None

    try:
        theme.setup_theme()
        root = ctk.CTk()
        root.withdraw()
    except Exception as exc:
        pytest.skip(f"Tk display unavailable: {exc}")

    try:
        view = AIChatView(root, DummyApp())
        view.pack(fill="both", expand=True)
        root.update()
        view.input_box.insert("1.0", "test")
        view._send_message()

        deadline = time.monotonic() + 3
        while view.waiting and time.monotonic() < deadline:
            root.update()
            time.sleep(0.05)

        assert view.waiting is False
        assert view.send_button.cget("text") == "Send"
        assert "Groq replied" in view.status_var.get()
    finally:
        root.destroy()
