from __future__ import annotations

import time

from app.gui.background_tasks import run_background_task


class FakeRoot:
    def __init__(self) -> None:
        self.callbacks = []

    def after(self, _ms: int, callback):
        self.callbacks.append(callback)

    def winfo_exists(self) -> bool:
        return True

    def pump(self, done, timeout: float = 2.0) -> None:
        deadline = time.monotonic() + timeout
        while not done() and time.monotonic() < deadline:
            callbacks = list(self.callbacks)
            self.callbacks.clear()
            for callback in callbacks:
                callback()
            time.sleep(0.01)


class FakeButton:
    def __init__(self) -> None:
        self.state = "normal"

    def cget(self, key: str) -> str:
        if key != "state":
            raise KeyError(key)
        return self.state

    def configure(self, **kwargs) -> None:
        if "state" in kwargs:
            self.state = kwargs["state"]

    def winfo_exists(self) -> bool:
        return True


def test_background_task_returns_success_on_after_callback() -> None:
    root = FakeRoot()
    seen = []

    run_background_task(root, "unit test task", lambda: 42, seen.append)
    root.pump(lambda: bool(seen))

    assert seen == [42]


def test_background_task_restores_disabled_widgets() -> None:
    root = FakeRoot()
    button = FakeButton()
    seen = []

    run_background_task(root, "disabled widget task", lambda: "done", seen.append, disabled_widgets=[button])

    assert button.state == "disabled"
    root.pump(lambda: bool(seen))
    assert button.state == "normal"
    assert seen == ["done"]
