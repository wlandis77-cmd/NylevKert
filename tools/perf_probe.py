"""Timing probe: drives the real app in-process and prints [TIMING] lines.

Runs against a TEMP COPY of the database so user data is never modified.
Usage: .venv\\Scripts\\python.exe tools\\perf_probe.py
"""
from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import app.identity as identity

# Redirect the database to a temp copy before the GUI module imports it.
_real_db = identity.database_path(ROOT)
_tmp_dir = Path(tempfile.mkdtemp(prefix="nyelvkert_perf_"))
_tmp_db = _tmp_dir / _real_db.name
if _real_db.exists():
    shutil.copy2(_real_db, _tmp_db)


def _patched_database_path(root):
    return _tmp_db


identity.database_path = _patched_database_path

import app.gui.app as gui_app

gui_app.database_path = _patched_database_path

import customtkinter as ctk

from app.gui import theme
from app.gui.widgets import clear_frame as real_clear_frame


TIMINGS: list[tuple[str, float]] = []


def log(label: str, seconds: float) -> None:
    TIMINGS.append((label, seconds))
    print(f"[TIMING] {label}: {seconds:.3f}s", flush=True)


def timed(label: str, fn, *args, **kwargs):
    start = perf_counter()
    result = fn(*args, **kwargs)
    log(label, perf_counter() - start)
    return result


def pump_with_slices(app, label: str, duration: float) -> None:
    """Process events one at a time, reporting the worst single-event stall."""
    import _tkinter

    start = perf_counter()
    deadline = start + duration
    max_slice = 0.0
    slices = 0
    while perf_counter() < deadline:
        before = perf_counter()
        processed = app.tk.dooneevent(_tkinter.DONT_WAIT)
        elapsed = perf_counter() - before
        if processed:
            slices += 1
            max_slice = max(max_slice, elapsed)
            if elapsed > 0.3:
                print(
                    f"[TIMING]   big slice #{slices} at +{before - start:.2f}s: {elapsed:.3f}s",
                    flush=True,
                )
    log(f"{label} [max single-event stall over {duration:.0f}s, {slices} events]", max_slice)


def timed_with_redraw(app, label: str, fn, *args, **kwargs):
    start = perf_counter()
    result = fn(*args, **kwargs)
    callback = perf_counter() - start
    start2 = perf_counter()
    app.update_idletasks()
    app.update()
    redraw = perf_counter() - start2
    log(f"{label} [callback]", callback)
    log(f"{label} [redraw after]", redraw)
    return result


def count_widgets(widget) -> int:
    total = 1
    for child in widget.winfo_children():
        total += count_widgets(child)
    return total


# Instrument clear_frame so we can see how much of each transition it takes.
def instrumented_clear_frame(frame):
    start = perf_counter()
    real_clear_frame(frame)
    print(f"[TIMING]   clear_frame({frame.__class__.__name__}): {perf_counter() - start:.3f}s", flush=True)


gui_app.clear_frame = instrumented_clear_frame


def main() -> None:
    print(f"Probe DB: {_tmp_db} (copy of {_real_db})", flush=True)

    start = perf_counter()
    app = gui_app.NyelvKertApp()
    log("app startup (incl. first view)", perf_counter() - start)
    app.update_idletasks()
    app.update()

    if not app.settings.get_bool("first_run_complete", False):
        app.settings.set("first_run_complete", "1")
        app._build_shell()
        app.show_dashboard()
        app.update()

    # --- font creation cost ---
    start = perf_counter()
    for _ in range(100):
        theme.font(theme.FONT_BODY, "bold")
    log("100x theme.font() creations", perf_counter() - start)

    # --- DB write cost (temp copy) ---
    start = perf_counter()
    for i in range(5):
        app.progress.save_activity_draft("probe_unit", "probe_lesson", "probe", f"q{i}", "answer")
    log("5x save_activity_draft (DB commit each)", perf_counter() - start)

    start = perf_counter()
    app.progress.record_attempt(
        "probe_unit", "probe_lesson", "probe", "q0", "a", "b", 100.0, {"correct": True}, passed=True
    )
    log("1x record_attempt (DB commit)", perf_counter() - start)

    # --- page navigation ---
    timed_with_redraw(app, "nav show_dashboard", app.show_dashboard)
    print(f"  widgets in content: {count_widgets(app.content)}", flush=True)
    timed_with_redraw(app, "nav show_learn (UnitView)", app.show_learn)
    print(f"  widgets in content: {count_widgets(app.content)}", flush=True)
    timed_with_redraw(app, "nav show_translation", app.show_translation)
    print(f"  widgets in content: {count_widgets(app.content)}", flush=True)
    timed_with_redraw(app, "nav show_vocabulary (ReviewView)", app.show_vocabulary)
    print(f"  widgets in content: {count_widgets(app.content)}", flush=True)
    timed_with_redraw(app, "nav show_progress", app.show_progress)
    start = perf_counter()
    app.show_roadmap()
    log("nav show_roadmap [callback]", perf_counter() - start)
    pump_with_slices(app, "roadmap streamed build", 8.0)
    start = perf_counter()
    app.show_dashboard()
    log("nav show_dashboard (2nd time) [callback]", perf_counter() - start)
    pump_with_slices(app, "leave roadmap (deferred teardown)", 4.0)

    # --- lesson view: find a lesson with vocabulary, then time the vocab Continue path ---
    lesson_target = None
    for unit in app.course.units:
        for lesson in unit.lessons:
            if lesson.vocabulary:
                lesson_target = (unit, lesson)
                break
        if lesson_target:
            break
    if lesson_target:
        unit, lesson = lesson_target
        # bypass lock checks: build the view directly the way show_lesson does
        from app.gui.lesson_view import LessonView

        view = timed_with_redraw(
            app,
            f"nav LessonView build ({unit.id}/{lesson.id})",
            lambda: app._set_view(
                lambda parent: LessonView(parent, app, unit, lesson, app.progress, app.scoring, app.grader)
            ),
        )
        if view is not None:
            print(f"  widgets in LessonView: {count_widgets(view)}", flush=True)
            # Simulate the vocab Continue/Check rebuild path exactly:
            scroll = ctk.CTkScrollableFrame(view, fg_color="transparent")
            scroll.grid_columnconfigure(0, weight=1)
            timed_with_redraw(app, "vocab _render_vocab_study (initial)", view._render_vocab_study, scroll)
            timed_with_redraw(app, "vocab _render_vocab_study (Continue rebuild)", view._render_vocab_study, scroll)
            scroll.destroy()

    # --- translation tiles: simulate tile click / Check / Continue ---
    app.show_translation()
    app.update()
    tview = app.content.winfo_children()[-1] if app.content.winfo_children() else None
    if tview is not None and hasattr(tview, "available_indices") and tview.available_indices:
        timed_with_redraw(app, "tiles _select_tile (tile click)", tview._select_tile, tview.available_indices[0])
        timed_with_redraw(app, "tiles _submit_current (Check)", tview._submit_current)
        timed_with_redraw(app, "tiles _continue_after_result (Continue)", tview._continue_after_result)

    # --- review: simulate Check Answer / grade (the reported Check buttons) ---
    app.show_vocabulary()
    app.update()
    rview = app.content.winfo_children()[-1] if app.content.winfo_children() else None
    if rview is not None and hasattr(rview, "_start_session"):
        timed_with_redraw(app, "review _start_session", rview._start_session)
        if getattr(rview, "current_card", None):
            rview.answer_var.set("proba")
            timed_with_redraw(app, "review _check_answer (Check)", rview._check_answer)
            from app.core.srs import RATING_GOOD

            timed_with_redraw(app, "review _grade Good (Next)", rview._grade, RATING_GOOD)
        else:
            print("  (no SRS card available; skipped check/grade)", flush=True)

    # --- pump the loop so deferred destroys finish; watch for errors ---
    pump_with_slices(app, "final idle drain", 6.0)

    print("\n=== SLOWEST ===", flush=True)
    for label, seconds in sorted(TIMINGS, key=lambda item: -item[1])[:12]:
        print(f"  {seconds:.3f}s  {label}", flush=True)

    app.destroy()


if __name__ == "__main__":
    main()
