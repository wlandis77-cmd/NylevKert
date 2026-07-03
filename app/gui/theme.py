from __future__ import annotations

import customtkinter as ctk


DEFAULT_APPEARANCE_MODE = "light"
APPEARANCE_MODES = ("light", "dark")
CURRENT_APPEARANCE_MODE = DEFAULT_APPEARANCE_MODE

_COLOR_NAMES = (
    "APP_BG",
    "PANEL_BG",
    "CARD_BG",
    "TEXT_ON_PRIMARY",
    "DANGER_HOVER",
    "SIDEBAR_BG",
    "PRIMARY",
    "PRIMARY_HOVER",
    "SECONDARY",
    "SUCCESS",
    "WARNING",
    "DANGER",
    "TEXT_PRIMARY",
    "TEXT_SECONDARY",
    "MUTED",
    "BORDER",
    "SOFT_PURPLE",
    "SOFT_BLUE",
    "SOFT_PINK",
    "SOFT_MINT",
    "SOFT_PEACH",
    "SOFT_GRAY",
    "WARNING_HOVER",
    "LOCKED_FG",
    "LOCKED_TEXT",
)

_PALETTES = {
    "light": {
        "APP_BG": "#F5FBF7",
        "PANEL_BG": "#FFFFFF",
        "CARD_BG": "#FFFFFF",
        "TEXT_ON_PRIMARY": "#FFFFFF",
        "DANGER_HOVER": "#E25757",
        "SIDEBAR_BG": "#E8F7EF",
        "PRIMARY": "#39B98F",
        "PRIMARY_HOVER": "#2D9B77",
        "SECONDARY": "#2F86A3",
        "SUCCESS": "#35B98D",
        "WARNING": "#FFA26F",
        "DANGER": "#FF6B6B",
        "TEXT_PRIMARY": "#102C3A",
        "TEXT_SECONDARY": "#435E63",
        "MUTED": "#6F8582",
        "BORDER": "#D8EADF",
        "SOFT_PURPLE": "#E7F7EF",
        "SOFT_BLUE": "#E8F6F8",
        "SOFT_PINK": "#FFECEA",
        "SOFT_MINT": "#E2F8EE",
        "SOFT_PEACH": "#FFF0E7",
        "SOFT_GRAY": "#F1F5F2",
        "WARNING_HOVER": "#F28C57",
        "LOCKED_FG": "#ECE9F3",
        "LOCKED_TEXT": "#716A86",
    },
    "dark": {
        "APP_BG": "#050B08",
        "PANEL_BG": "#08120E",
        "CARD_BG": "#0D1813",
        "TEXT_ON_PRIMARY": "#F4FFF9",
        "DANGER_HOVER": "#D95D63",
        "SIDEBAR_BG": "#07110D",
        "PRIMARY": "#1F8F63",
        "PRIMARY_HOVER": "#27A978",
        "SECONDARY": "#4CB09A",
        "SUCCESS": "#52C995",
        "WARNING": "#F0B060",
        "DANGER": "#F76F7A",
        "TEXT_PRIMARY": "#EAF8F0",
        "TEXT_SECONDARY": "#B8CEC4",
        "MUTED": "#86A196",
        "BORDER": "#244238",
        "SOFT_PURPLE": "#10241B",
        "SOFT_BLUE": "#10262A",
        "SOFT_PINK": "#301D22",
        "SOFT_MINT": "#123125",
        "SOFT_PEACH": "#2F2617",
        "SOFT_GRAY": "#17231E",
        "WARNING_HOVER": "#D29550",
        "LOCKED_FG": "#1C2723",
        "LOCKED_TEXT": "#84988E",
    },
}

_STATUS_TEXT = {
    "light": {
        "complete": "#176E60",
        "ready": "#246F84",
        "in_progress": "#2D9B77",
        "needs_practice": "#9A5A0F",
        "locked": "#716A86",
        "bad": "#A83452",
    },
    "dark": {
        "complete": "#A7F0C8",
        "ready": "#A2E6F0",
        "in_progress": "#86E0B8",
        "needs_practice": "#FFD18B",
        "locked": "#9BAEA5",
        "bad": "#FF9CAD",
    },
}

APP_BG = ""
PANEL_BG = ""
CARD_BG = ""
TEXT_ON_PRIMARY = ""
DANGER_HOVER = ""
SIDEBAR_BG = ""
PRIMARY = ""
PRIMARY_HOVER = ""
SECONDARY = ""
SUCCESS = ""
WARNING = ""
DANGER = ""
TEXT_PRIMARY = ""
TEXT_SECONDARY = ""
MUTED = ""
BORDER = ""
SOFT_PURPLE = ""
SOFT_BLUE = ""
SOFT_PINK = ""
SOFT_MINT = ""
SOFT_PEACH = ""
SOFT_GRAY = ""
WARNING_HOVER = ""
LOCKED_FG = ""
LOCKED_TEXT = ""
STATUS_STYLES: dict[str, tuple[str, str, str]] = {}

RADIUS_SM = 6
RADIUS_MD = 8
RADIUS_LG = 8
RADIUS_XL = 8

PAD_XS = 4
PAD_SM = 8
PAD_MD = 14
PAD_LG = 22
PAD_XL = 30

SIDEBAR_WIDTH = 218
BUTTON_HEIGHT = 40
TILE_MIN_HEIGHT = 124
CONTENT_MAX_WIDTH = 1040

FONT_FAMILY = "Segoe UI"
FONT_TITLE = 30
FONT_HEADING = 22
FONT_SUBHEADING = 19
FONT_BODY = 15
FONT_BODY_LARGE = 16
FONT_SMALL = 13
FONT_BUTTON = 15


def normalized_appearance_mode(mode: str | None) -> str:
    value = (mode or DEFAULT_APPEARANCE_MODE).strip().lower()
    return value if value in APPEARANCE_MODES else DEFAULT_APPEARANCE_MODE


def _build_status_styles(mode: str) -> dict[str, tuple[str, str, str]]:
    text = _STATUS_TEXT[mode]
    return {
        "complete": (SOFT_MINT, text["complete"], "Complete"),
        "completed": (SOFT_MINT, text["complete"], "Complete"),
        "good": (SOFT_MINT, text["complete"], "Complete"),
        "ready": (SOFT_BLUE, text["ready"], "Ready"),
        "in_progress": (SOFT_PURPLE, text["in_progress"], "In Progress"),
        "needs_practice": (SOFT_PEACH, text["needs_practice"], "Needs Practice"),
        "warn": (SOFT_PEACH, text["needs_practice"], "Needs Practice"),
        "locked": (SOFT_GRAY, text["locked"], "Locked"),
        "neutral": (SOFT_GRAY, text["locked"], "Planned"),
        "planned": (SOFT_GRAY, text["locked"], "Planned"),
        "placeholder": (SOFT_PURPLE, text["in_progress"], "Placeholder"),
        "draft": (SOFT_BLUE, text["ready"], "Draft"),
        "draft_playable": (SOFT_MINT, text["complete"], "Draft Playable"),
        "bad": (SOFT_PINK, text["bad"], "Needs Attention"),
        "due": (SOFT_PINK, text["bad"], "Due"),
    }


def _apply_palette(mode: str) -> str:
    normalized = normalized_appearance_mode(mode)
    palette = _PALETTES[normalized]
    globals().update({name: palette[name] for name in _COLOR_NAMES})
    globals()["STATUS_STYLES"] = _build_status_styles(normalized)
    globals()["CURRENT_APPEARANCE_MODE"] = normalized
    return normalized


def setup_theme(mode: str | None = None) -> str:
    normalized = _apply_palette(mode or DEFAULT_APPEARANCE_MODE)
    ctk.set_appearance_mode(normalized)
    ctk.set_default_color_theme("green")
    return normalized


def font(size: int = FONT_BODY, weight: str | None = None) -> ctk.CTkFont:
    return ctk.CTkFont(family=FONT_FAMILY, size=size, weight=weight)


def status_style(status: str) -> tuple[str, str, str]:
    return STATUS_STYLES.get(status, STATUS_STYLES["neutral"])


_apply_palette(DEFAULT_APPEARANCE_MODE)
