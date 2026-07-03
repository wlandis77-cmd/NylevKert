from __future__ import annotations

from math import ceil
from pathlib import Path
from tkinter import PhotoImage

import customtkinter as ctk

from app.identity import APP_NAME


ASSET_DIR = Path(__file__).resolve().parents[1] / "assets" / "images"
WORDMARK_PATH = ASSET_DIR / "nyelvkert_word_logo.png"
ICON_PATH = ASSET_DIR / "nyelvkert_logo.png"


def load_brand_image(kind: str, max_width: int, max_height: int | None = None) -> PhotoImage | None:
    path = WORDMARK_PATH if kind == "wordmark" else ICON_PATH
    if not path.exists():
        return None
    try:
        image = PhotoImage(file=str(path))
        width_factor = ceil(image.width() / max_width) if max_width else 1
        height_factor = ceil(image.height() / max_height) if max_height else 1
        factor = max(1, width_factor, height_factor)
        return image.subsample(factor, factor) if factor > 1 else image
    except Exception:
        return None


def brand_label(
    master,
    kind: str,
    max_width: int,
    max_height: int | None = None,
    fallback_text: str = APP_NAME,
    **kwargs,
) -> ctk.CTkLabel:
    image = load_brand_image(kind, max_width=max_width, max_height=max_height)
    if image:
        label = ctk.CTkLabel(master, text="", image=image, **kwargs)
        label._brand_image = image
        return label
    return ctk.CTkLabel(master, text=fallback_text, **kwargs)


def set_window_icon(window) -> None:
    image = load_brand_image("icon", max_width=128, max_height=128)
    if not image:
        return
    window.iconphoto(True, image)
    window._brand_window_icon = image
