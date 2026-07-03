from __future__ import annotations

import tkinter
from typing import Callable

import customtkinter as ctk

from app.gui import theme
from app.gui.components import PillBadge, SecondaryButton


class ViewFrame(ctk.CTkFrame):
    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self.grid_columnconfigure(0, weight=1)


def clear_frame(frame: ctk.CTkFrame) -> None:
    for child in frame.winfo_children():
        child.destroy()


def defer_destroy(widget, batch_size: int = 15, interval_ms: int = 10) -> None:
    """Hide *widget* immediately, then destroy its tree in small batches.

    CustomTkinter widgets take several milliseconds each to destroy, so tearing
    down a large view synchronously freezes the UI. Hiding is instant; the real
    destruction happens between repaints so the event loop stays responsive.
    """
    try:
        if widget is None or not widget.winfo_exists():
            return
        host = widget.winfo_toplevel()
        widget.grid_remove()
        widget.pack_forget()
        widget.place_forget()
    except Exception:
        return
    doomed: list = []
    stack = [widget]
    while stack:
        item = stack.pop()
        doomed.append(item)
        try:
            # Widgets are destroyed leaves-first across event-loop ticks, so a
            # composite widget may outlive its internal canvas for a moment.
            # Dropping the <Configure> redraw handler now prevents it from
            # firing against those half-destroyed widgets.
            tkinter.Misc.unbind(item, "<Configure>")
        except Exception:
            pass
        try:
            stack.extend(item.winfo_children())
        except Exception:
            pass
    doomed.reverse()  # leaves before parents keeps each batch's work bounded
    index = 0

    def destroy_batch() -> None:
        nonlocal index
        end = min(index + batch_size, len(doomed))
        while index < end:
            item = doomed[index]
            index += 1
            try:
                if item.winfo_exists():
                    item.destroy()
            except Exception:
                pass
        if index < len(doomed):
            try:
                host.after(interval_ms, destroy_batch)
            except Exception:
                pass

    try:
        host.after(interval_ms, destroy_batch)
    except Exception:
        widget.destroy()


def swap_children(container, build: Callable[[], object]):
    """Replace *container*'s children without ever showing an empty frame.

    Builds the new children first (the old ones stay on screen while the
    blocked event loop holds the current frame), then hides and lazily
    destroys the old children. Returns whatever *build* returns.
    """
    old_children = list(container.winfo_children())
    result = build()
    for child in old_children:
        defer_destroy(child)
    return result


def section_title(parent, title: str, subtitle: str = "") -> None:
    label = ctk.CTkLabel(
        parent,
        text=title,
        text_color=theme.TEXT_PRIMARY,
        font=theme.font(theme.FONT_HEADING, "bold"),
        anchor="w",
    )
    label.grid(row=parent.grid_size()[1], column=0, sticky="ew", padx=theme.PAD_LG, pady=(theme.PAD_LG, 4))
    if subtitle:
        sub = ctk.CTkLabel(parent, text=subtitle, text_color=theme.TEXT_SECONDARY, anchor="w", wraplength=850, justify="left")
        sub.grid(row=parent.grid_size()[1], column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_MD))


def make_card(parent, row: int, column: int = 0, columnspan: int = 1, padx: int = 16, pady: int = 10):
    card = ctk.CTkFrame(
        parent,
        corner_radius=theme.RADIUS_LG,
        fg_color=theme.CARD_BG,
        border_color=theme.BORDER,
        border_width=1,
    )
    card.grid(row=row, column=column, columnspan=columnspan, sticky="nsew", padx=padx, pady=pady)
    card.grid_columnconfigure(0, weight=1)
    return card


def small_button(parent, text: str, command: Callable[[], None], width: int = 120):
    return SecondaryButton(parent, text=text, width=width, height=32, command=command)


def status_label(parent, text: str, status: str = "neutral"):
    return PillBadge(parent, text=text, status=status)


def add_accent_helper(parent, insert_callback: Callable[[str], None], row: int) -> None:
    frame = ctk.CTkFrame(parent, fg_color="transparent")
    frame.grid(row=row, column=0, sticky="w", padx=12, pady=(4, 8))
    accents = ["\u00e1", "\u00e9", "\u00ed", "\u00f3", "\u00f6", "\u0151", "\u00fa", "\u00fc", "\u0171"]
    for index, char in enumerate(accents):
        ctk.CTkButton(
            frame,
            text=char,
            width=34,
            height=28,
            corner_radius=6,
            command=lambda c=char: insert_callback(c),
        ).grid(row=0, column=index, padx=2)
