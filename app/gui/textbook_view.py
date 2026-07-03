from __future__ import annotations

from io import BytesIO
from pathlib import Path

import customtkinter as ctk

from app.core.textbook import EpubTextbook, TextbookBlock, TextbookChapter
from app.gui import theme
from app.gui.components import AppCard, EmptyStateCard
from app.gui.widgets import ViewFrame, clear_frame

try:
    from PIL import Image
except Exception:  # pragma: no cover - depends on local install
    Image = None


class TextbookView(ViewFrame):
    def __init__(self, master, app):
        super().__init__(master)
        self.app = app
        self.textbook: EpubTextbook | None = None
        self.chapter_var = ctk.StringVar(value="")
        self.chapter_lookup: dict[str, TextbookChapter] = {}
        self.body: ctk.CTkScrollableFrame | None = None
        self._image_refs: list[ctk.CTkImage] = []
        self._load_initial_textbook()
        self.render()

    def _load_initial_textbook(self) -> None:
        textbook_path = self.app.root_dir / "data_static" / "hungarian" / "textbook" / "hungarian_textbook.epub"
        if textbook_path.exists():
            self._load_textbook(textbook_path)

    def _load_textbook(self, path: Path) -> None:
        self.textbook = EpubTextbook(path)
        self.chapter_lookup = {chapter.label: chapter for chapter in self.textbook.chapters}
        if self.textbook.chapters:
            self.chapter_var.set(self.textbook.chapters[0].label)

    def render(self) -> None:
        clear_frame(self)
        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        topbar = ctk.CTkFrame(self, fg_color="transparent")
        topbar.grid(row=0, column=0, sticky="ew", padx=theme.PAD_LG, pady=(theme.PAD_LG, theme.PAD_MD))
        topbar.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(
            topbar,
            text="Textbook",
            text_color=theme.TEXT_PRIMARY,
            font=theme.font(30, "bold"),
            anchor="w",
        ).grid(row=0, column=0, sticky="w", padx=(0, theme.PAD_LG))

        if self.textbook is not None:
            ctk.CTkLabel(
                topbar,
                text=self.textbook.title,
                text_color=theme.TEXT_SECONDARY,
                anchor="w",
            ).grid(row=0, column=1, sticky="ew")
            ctk.CTkComboBox(
                topbar,
                values=list(self.chapter_lookup),
                variable=self.chapter_var,
                command=lambda _value: self._render_chapter(),
                width=380,
                state="readonly",
            ).grid(row=0, column=2, sticky="e", padx=(theme.PAD_MD, theme.PAD_SM))

        if self.textbook is None:
            self._render_empty_state()
            return

        self.body = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.body.grid(row=1, column=0, sticky="nsew", padx=theme.PAD_LG, pady=(0, theme.PAD_LG))
        self.body.grid_columnconfigure(0, weight=1)
        self._render_chapter()

    def _render_empty_state(self) -> None:
        frame = ctk.CTkFrame(self, fg_color="transparent")
        frame.grid(row=1, column=0, sticky="nsew", padx=theme.PAD_LG, pady=(0, theme.PAD_LG))
        frame.grid_columnconfigure(0, weight=1)
        EmptyStateCard(
            frame,
            title="Bundled textbook unavailable",
            message="The bundled NyelvKert EPUB could not be found in the program data folder.",
        ).grid(row=0, column=0, sticky="ew")

    def _render_chapter(self) -> None:
        if self.body is None:
            return
        clear_frame(self.body)
        self._image_refs = []
        chapter = self.chapter_lookup.get(self.chapter_var.get())
        if chapter is None:
            return
        article = AppCard(self.body)
        article.grid(row=0, column=0, sticky="ew")
        article.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            article,
            text=chapter.title,
            text_color=theme.TEXT_PRIMARY,
            font=theme.font(theme.FONT_HEADING, "bold"),
            anchor="w",
            wraplength=860,
            justify="left",
        ).grid(row=0, column=0, sticky="ew", padx=theme.PAD_XL, pady=(theme.PAD_LG, theme.PAD_MD))
        row = 1
        for block in chapter.blocks:
            self._render_block(article, row, block)
            row += 1

    def _render_block(self, parent, row: int, block: TextbookBlock) -> None:
        if block.kind == "image":
            self._render_image(parent, row, block.image_path)
            return
        if block.kind == "table":
            self._render_table(parent, row, block)
            return
        if block.kind == "heading":
            ctk.CTkLabel(
                parent,
                text=block.text,
                text_color=theme.TEXT_PRIMARY,
                font=theme.font(theme.FONT_SUBHEADING, "bold"),
                anchor="w",
                wraplength=860,
                justify="left",
            ).grid(row=row, column=0, sticky="ew", padx=theme.PAD_XL, pady=(theme.PAD_MD, theme.PAD_SM))
            return
        prefix = "- " if block.kind == "list" else ""
        ctk.CTkLabel(
            parent,
            text=f"{prefix}{block.text}",
            text_color=theme.TEXT_PRIMARY,
            font=theme.font(theme.FONT_BODY_LARGE),
            anchor="w",
            wraplength=880,
            justify="left",
        ).grid(row=row, column=0, sticky="ew", padx=theme.PAD_XL, pady=(0, theme.PAD_MD))

    def _render_table(self, parent, row: int, block: TextbookBlock) -> None:
        box = ctk.CTkFrame(parent, fg_color=theme.SOFT_BLUE, corner_radius=theme.RADIUS_MD)
        box.grid(row=row, column=0, sticky="ew", padx=theme.PAD_XL, pady=(theme.PAD_SM, theme.PAD_MD))
        box.grid_columnconfigure(0, weight=1)
        for index, cells in enumerate(block.rows):
            text = "    |    ".join(cell for cell in cells if cell)
            ctk.CTkLabel(
                box,
                text=text,
                text_color=theme.TEXT_PRIMARY,
                anchor="w",
                wraplength=820,
                justify="left",
                font=theme.font(theme.FONT_BODY),
            ).grid(row=index, column=0, sticky="ew", padx=theme.PAD_MD, pady=(theme.PAD_SM if index == 0 else 2, theme.PAD_SM if index == len(block.rows) - 1 else 2))

    def _render_image(self, parent, row: int, image_path: str) -> None:
        if self.textbook is None:
            return
        if Image is None:
            ctk.CTkLabel(
                parent,
                text=f"Image unavailable without Pillow: {image_path}",
                text_color=theme.WARNING,
                anchor="w",
                wraplength=860,
                justify="left",
            ).grid(row=row, column=0, sticky="ew", padx=theme.PAD_XL, pady=theme.PAD_SM)
            return
        try:
            image = Image.open(BytesIO(self.textbook.image_bytes(image_path)))
            image.thumbnail((860, 520))
            ctk_image = ctk.CTkImage(light_image=image, dark_image=image, size=image.size)
            self._image_refs.append(ctk_image)
            ctk.CTkLabel(parent, text="", image=ctk_image).grid(
                row=row, column=0, sticky="w", padx=theme.PAD_XL, pady=(theme.PAD_SM, theme.PAD_MD)
            )
        except Exception as exc:
            ctk.CTkLabel(
                parent,
                text=f"Image could not be rendered: {image_path} ({exc})",
                text_color=theme.WARNING,
                anchor="w",
                wraplength=860,
                justify="left",
            ).grid(row=row, column=0, sticky="ew", padx=theme.PAD_XL, pady=theme.PAD_SM)

    def _show_error(self, message: str) -> None:
        clear_frame(self)
        AppCard(self, title="Textbook unavailable", subtitle=message, accent=theme.SOFT_PINK).grid(
            row=0, column=0, sticky="ew", padx=theme.PAD_LG, pady=theme.PAD_LG
        )
