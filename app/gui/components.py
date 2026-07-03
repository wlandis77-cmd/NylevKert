from __future__ import annotations

from typing import Callable

import customtkinter as ctk

from app.gui import theme


class AppCard(ctk.CTkFrame):
    def __init__(self, master, title: str = "", subtitle: str = "", accent: str | None = None, **kwargs):
        super().__init__(
            master,
            fg_color=accent or theme.CARD_BG,
            border_color=theme.BORDER,
            border_width=1,
            corner_radius=theme.RADIUS_LG,
            **kwargs,
        )
        self.grid_columnconfigure(0, weight=1)
        self._content_row = 0
        if title:
            ctk.CTkLabel(
                self,
                text=title,
                text_color=theme.TEXT_PRIMARY,
                font=theme.font(theme.FONT_SUBHEADING, "bold"),
                anchor="w",
            ).grid(row=self._content_row, column=0, sticky="ew", padx=theme.PAD_LG, pady=(theme.PAD_LG, 2))
            self._content_row += 1
        if subtitle:
            ctk.CTkLabel(
                self,
                text=subtitle,
                text_color=theme.TEXT_SECONDARY,
                font=theme.font(theme.FONT_BODY),
                anchor="w",
                wraplength=880,
                justify="left",
            ).grid(row=self._content_row, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_MD))
            self._content_row += 1


class PillBadge(ctk.CTkLabel):
    def __init__(self, master, text: str, status: str = "neutral", **kwargs):
        fg, text_color, default_text = theme.status_style(status)
        super().__init__(
            master,
            text=text or default_text,
            fg_color=fg,
            text_color=text_color,
            corner_radius=theme.RADIUS_SM,
            height=28,
            padx=10,
            font=theme.font(theme.FONT_SMALL, "bold"),
            **kwargs,
        )


class PrimaryButton(ctk.CTkButton):
    def __init__(self, master, text: str, command: Callable[[], None] | None = None, **kwargs):
        super().__init__(
            master,
            text=text,
            command=command,
            height=theme.BUTTON_HEIGHT,
            corner_radius=theme.RADIUS_MD,
            fg_color=theme.PRIMARY,
            hover_color=theme.PRIMARY_HOVER,
            text_color=theme.TEXT_ON_PRIMARY,
            font=theme.font(theme.FONT_BUTTON, "bold"),
            **kwargs,
        )


class SecondaryButton(ctk.CTkButton):
    def __init__(self, master, text: str, command: Callable[[], None] | None = None, **kwargs):
        super().__init__(
            master,
            text=text,
            command=command,
            height=theme.BUTTON_HEIGHT,
            corner_radius=theme.RADIUS_MD,
            fg_color=theme.SOFT_PURPLE,
            hover_color=theme.BORDER,
            text_color=theme.PRIMARY,
            font=theme.font(theme.FONT_BUTTON, "bold"),
            **kwargs,
        )


class DangerButton(ctk.CTkButton):
    def __init__(self, master, text: str, command: Callable[[], None] | None = None, **kwargs):
        super().__init__(
            master,
            text=text,
            command=command,
            height=theme.BUTTON_HEIGHT,
            corner_radius=theme.RADIUS_MD,
            fg_color=theme.DANGER,
            hover_color=theme.DANGER_HOVER,
            text_color=theme.TEXT_ON_PRIMARY,
            font=theme.font(theme.FONT_BUTTON, "bold"),
            **kwargs,
        )


class WarningButton(ctk.CTkButton):
    def __init__(self, master, text: str, command: Callable[[], None] | None = None, **kwargs):
        super().__init__(
            master,
            text=text,
            command=command,
            height=theme.BUTTON_HEIGHT,
            corner_radius=theme.RADIUS_MD,
            fg_color=theme.WARNING,
            hover_color=theme.WARNING_HOVER,
            text_color=theme.TEXT_PRIMARY,
            font=theme.font(theme.FONT_BUTTON, "bold"),
            **kwargs,
        )


class LockedButton(ctk.CTkButton):
    def __init__(self, master, text: str = "Locked", **kwargs):
        super().__init__(
            master,
            text=text,
            command=None,
            height=theme.BUTTON_HEIGHT,
            corner_radius=theme.RADIUS_MD,
            fg_color=theme.LOCKED_FG,
            hover_color=theme.LOCKED_FG,
            text_color=theme.LOCKED_TEXT,
            font=theme.font(theme.FONT_BUTTON, "bold"),
            state="disabled",
            **kwargs,
        )


class StatCard(AppCard):
    def __init__(self, master, label: str, value: str, accent: str | None = None, **kwargs):
        super().__init__(master, accent=accent or theme.SOFT_PURPLE, **kwargs)
        ctk.CTkLabel(
            self,
            text=label,
            text_color=theme.TEXT_SECONDARY,
            font=theme.font(theme.FONT_SMALL, "bold"),
            anchor="w",
        ).grid(row=0, column=0, sticky="ew", padx=theme.PAD_MD, pady=(theme.PAD_MD, 0))
        ctk.CTkLabel(
            self,
            text=value,
            text_color=theme.TEXT_PRIMARY,
            font=theme.font(24, "bold"),
            anchor="w",
        ).grid(row=1, column=0, sticky="ew", padx=theme.PAD_MD, pady=(2, theme.PAD_MD))


class MiniProgressBar(ctk.CTkProgressBar):
    def __init__(self, master, value: float = 0, **kwargs):
        super().__init__(
            master,
            height=12,
            corner_radius=theme.RADIUS_SM,
            fg_color=theme.SOFT_GRAY,
            progress_color=theme.PRIMARY,
            **kwargs,
        )
        self.set(max(0.0, min(1.0, value)))


class ProgressCard(AppCard):
    def __init__(
        self,
        master,
        title: str,
        subtitle: str,
        percent: float,
        action_text: str = "",
        command: Callable[[], None] | None = None,
        **kwargs,
    ):
        super().__init__(master, title=title, subtitle=subtitle, **kwargs)
        row = self._content_row
        label_row = ctk.CTkFrame(self, fg_color="transparent")
        label_row.grid(row=row, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_SM))
        label_row.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            label_row,
            text="Progress",
            text_color=theme.MUTED,
            font=theme.font(theme.FONT_SMALL, "bold"),
            anchor="w",
        ).grid(row=0, column=0, sticky="ew")
        ctk.CTkLabel(
            label_row,
            text=f"{percent:.0f}%",
            text_color=theme.TEXT_SECONDARY,
            font=theme.font(theme.FONT_SMALL, "bold"),
        ).grid(row=0, column=1)
        MiniProgressBar(self, percent / 100).grid(row=row + 1, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_MD))
        if action_text and command:
            SecondaryButton(self, action_text, command=command).grid(
                row=row + 2, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_LG)
            )


class SectionHeader(ctk.CTkFrame):
    def __init__(self, master, title: str, subtitle: str = "", action_text: str = "", command: Callable[[], None] | None = None):
        super().__init__(master, fg_color="transparent")
        self.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            self,
            text=title,
            text_color=theme.TEXT_PRIMARY,
            font=theme.font(theme.FONT_HEADING, "bold"),
            anchor="w",
        ).grid(row=0, column=0, sticky="ew")
        if subtitle:
            ctk.CTkLabel(
                self,
                text=subtitle,
                text_color=theme.TEXT_SECONDARY,
                anchor="w",
                wraplength=840,
                justify="left",
            ).grid(row=1, column=0, sticky="ew", pady=(2, 0))
        if action_text and command:
            SecondaryButton(self, action_text, command=command, width=150).grid(row=0, column=1, rowspan=2, padx=(theme.PAD_MD, 0))


class EmptyStateCard(AppCard):
    def __init__(self, master, title: str, message: str, **kwargs):
        super().__init__(master, accent=theme.SOFT_PEACH, **kwargs)
        ctk.CTkLabel(self, text=title, text_color=theme.TEXT_PRIMARY, font=theme.font(theme.FONT_SUBHEADING, "bold")).grid(
            row=0, column=0, sticky="ew", padx=theme.PAD_LG, pady=(theme.PAD_LG, 4)
        )
        ctk.CTkLabel(
            self,
            text=message,
            text_color=theme.TEXT_SECONDARY,
            wraplength=840,
            justify="left",
            anchor="w",
        ).grid(row=1, column=0, sticky="ew", padx=theme.PAD_LG, pady=(0, theme.PAD_LG))


class ActivityTile(AppCard):
    def __init__(
        self,
        master,
        icon: str,
        title: str,
        description: str,
        status: str,
        action_text: str,
        command: Callable[[], None] | None = None,
        enabled: bool = True,
        button_style: str = "secondary",
        **kwargs,
    ):
        super().__init__(master, **kwargs)
        self.configure(height=theme.TILE_MIN_HEIGHT)
        self.grid_propagate(False)
        self.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(
            self,
            text=icon,
            width=44,
            height=44,
            fg_color=theme.SOFT_PURPLE,
            corner_radius=22,
            font=theme.font(22),
            text_color=theme.PRIMARY,
        ).grid(
            row=0, column=0, rowspan=3, sticky="ns", padx=(theme.PAD_MD, theme.PAD_SM), pady=theme.PAD_MD
        )
        ctk.CTkLabel(
            self,
            text=title,
            text_color=theme.TEXT_PRIMARY,
            font=theme.font(theme.FONT_BODY, "bold"),
            anchor="w",
        ).grid(row=0, column=1, sticky="ew", pady=(theme.PAD_MD, 2))
        ctk.CTkLabel(
            self,
            text=description,
            text_color=theme.TEXT_SECONDARY,
            font=theme.font(theme.FONT_SMALL),
            anchor="w",
            wraplength=300,
            justify="left",
        ).grid(row=1, column=1, sticky="ew", pady=(0, theme.PAD_SM))
        PillBadge(self, "", status=status).grid(row=2, column=1, sticky="w", pady=(0, theme.PAD_MD))
        button = self._button(action_text, command, enabled, button_style)
        button.grid(row=0, column=2, rowspan=3, sticky="e", padx=theme.PAD_MD)

    def _button(self, text: str, command: Callable[[], None] | None, enabled: bool, style: str):
        if not enabled or style == "locked":
            return LockedButton(self, text=text)
        if style == "primary":
            return PrimaryButton(self, text, command=command, width=106)
        if style == "warning":
            return WarningButton(self, text, command=command, width=106)
        return SecondaryButton(self, text, command=command, width=106)


class LevelPill(ctk.CTkLabel):
    def __init__(self, master, level: str, subtitle: str = "", accent: str | None = None):
        text = f"{level}\n{subtitle}" if subtitle else level
        super().__init__(
            master,
            text=text,
            fg_color=accent or theme.SOFT_PURPLE,
            text_color=theme.TEXT_PRIMARY,
            corner_radius=theme.RADIUS_MD,
            height=54,
            font=theme.font(theme.FONT_SMALL, "bold"),
        )

