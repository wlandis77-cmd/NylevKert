from __future__ import annotations

import inspect
import logging
import queue
import threading
import time
import traceback
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any, TypeVar


ResultT = TypeVar("ResultT")
StatusCallback = Callable[[str], None]
WorkFn = Callable[[], ResultT] | Callable[[StatusCallback], ResultT]

LOGGER = logging.getLogger("nyelvkert.performance")


@dataclass
class BackgroundTaskHandle:
    task_name: str
    thread: threading.Thread

    @property
    def running(self) -> bool:
        return self.thread.is_alive()


def run_background_task(
    root: Any,
    task_name: str,
    work_fn: WorkFn[ResultT],
    on_success: Callable[[ResultT], None],
    on_error: Callable[[BaseException], None] | None = None,
    on_status: Callable[[str], None] | None = None,
    disabled_widgets: Iterable[Any] = (),
    poll_ms: int = 50,
    daemon: bool = True,
) -> BackgroundTaskHandle:
    """Run slow work off the Tk thread and deliver callbacks through ``after``.

    ``work_fn`` runs on a background thread. It may accept no arguments, or one
    status callback. ``on_success``, ``on_error``, ``on_status``, and widget state
    changes always run on the Tk thread.
    """

    results: queue.Queue[tuple[str, Any]] = queue.Queue()
    disabled = [widget for widget in disabled_widgets if widget is not None]
    previous_states: list[tuple[Any, str | None]] = []

    for widget in disabled:
        try:
            previous_states.append((widget, str(widget.cget("state"))))
            widget.configure(state="disabled")
        except Exception:
            previous_states.append((widget, None))

    def report_status(message: str) -> None:
        results.put(("status", str(message)))

    def worker() -> None:
        started = time.perf_counter()
        try:
            result = _call_work_fn(work_fn, report_status)
        except Exception as exc:
            elapsed = time.perf_counter() - started
            LOGGER.exception("Background task failed: %s after %.3fs", task_name, elapsed)
            results.put(("error", (exc, traceback.format_exc(), elapsed)))
            return
        elapsed = time.perf_counter() - started
        LOGGER.info("Background task completed: %s in %.3fs", task_name, elapsed)
        results.put(("success", (result, elapsed)))

    def restore_widgets() -> None:
        for widget, state in previous_states:
            try:
                if widget.winfo_exists():
                    widget.configure(state=state or "normal")
            except Exception:
                pass

    def poll() -> None:
        try:
            if hasattr(root, "winfo_exists") and not root.winfo_exists():
                return
        except Exception:
            return

        terminal_seen = False
        while True:
            try:
                kind, payload = results.get_nowait()
            except queue.Empty:
                break

            if kind == "status":
                if on_status is not None:
                    on_status(str(payload))
                continue

            terminal_seen = True
            restore_widgets()
            if kind == "success":
                result, _elapsed = payload
                on_success(result)
            elif kind == "error":
                exc, _tb, _elapsed = payload
                if on_error is not None:
                    on_error(exc)
                else:
                    LOGGER.error("Unhandled background task error in %s: %s", task_name, exc)

        if not terminal_seen:
            try:
                root.after(max(10, int(poll_ms)), poll)
            except Exception:
                pass

    thread = threading.Thread(target=worker, name=f"NyelvKert-{task_name}", daemon=daemon)
    thread.start()
    try:
        root.after(max(10, int(poll_ms)), poll)
    except Exception:
        pass
    return BackgroundTaskHandle(task_name=task_name, thread=thread)


def _call_work_fn(work_fn: WorkFn[ResultT], report_status: StatusCallback) -> ResultT:
    try:
        signature = inspect.signature(work_fn)
    except (TypeError, ValueError):
        return work_fn()  # type: ignore[misc]
    parameters = list(signature.parameters.values())
    accepts_status = any(parameter.kind == inspect.Parameter.VAR_POSITIONAL for parameter in parameters)
    accepts_status = accepts_status or any(
        parameter.default is inspect.Parameter.empty
        and parameter.kind in {inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD}
        for parameter in parameters
    )
    if accepts_status:
        return work_fn(report_status)  # type: ignore[misc]
    return work_fn()  # type: ignore[misc]
