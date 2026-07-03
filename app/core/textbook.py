from __future__ import annotations

import posixpath
import re
import zipfile
from dataclasses import dataclass, field
from html import unescape
from pathlib import Path
from typing import Any
from urllib.parse import unquote
from xml.etree import ElementTree as ET


class TextbookError(ValueError):
    """Raised when a local EPUB textbook cannot be read."""


@dataclass(frozen=True)
class TextbookBlock:
    kind: str
    text: str = ""
    image_path: str = ""
    rows: list[list[str]] = field(default_factory=list)


@dataclass(frozen=True)
class TextbookChapter:
    index: int
    label: str
    title: str
    path: str
    blocks: list[TextbookBlock]


class EpubTextbook:
    def __init__(self, path: Path | str):
        self.path = Path(path)
        if not self.path.exists():
            raise TextbookError(f"Missing textbook EPUB: {self.path}")
        self.title = ""
        self.chapters = self._load_chapters()

    def image_bytes(self, image_path: str) -> bytes:
        with zipfile.ZipFile(self.path) as archive:
            return archive.read(image_path)

    def _load_chapters(self) -> list[TextbookChapter]:
        try:
            with zipfile.ZipFile(self.path) as archive:
                package_path = _package_path(archive)
                package_dir = posixpath.dirname(package_path)
                package = ET.fromstring(archive.read(package_path))
                self.title = _metadata_title(package) or self.path.stem
                manifest = _manifest(package)
                spine_ids = _spine_ids(package)
                chapters: list[TextbookChapter] = []
                for item_id in spine_ids:
                    item = manifest.get(item_id)
                    if not item:
                        continue
                    href = item.get("href", "")
                    media_type = item.get("media-type", "")
                    if media_type not in {"application/xhtml+xml", "text/html"} or not href:
                        continue
                    chapter_path = posixpath.normpath(posixpath.join(package_dir, href))
                    blocks = _parse_chapter_blocks(archive.read(chapter_path), chapter_path)
                    title = _chapter_title(blocks, fallback=f"Chapter {len(chapters) + 1}")
                    label = f"{len(chapters) + 1:02d}. {title}"
                    chapters.append(
                        TextbookChapter(
                            index=len(chapters),
                            label=label,
                            title=title,
                            path=chapter_path,
                            blocks=blocks,
                        )
                    )
                if not chapters:
                    raise TextbookError("The EPUB has no readable chapter files.")
                return chapters
        except TextbookError:
            raise
        except Exception as exc:
            raise TextbookError(f"Could not read textbook EPUB: {exc}") from exc


def _package_path(archive: zipfile.ZipFile) -> str:
    try:
        container = ET.fromstring(archive.read("META-INF/container.xml"))
    except KeyError as exc:
        raise TextbookError("The EPUB is missing META-INF/container.xml.") from exc
    for element in container.iter():
        if _local_name(element.tag) == "rootfile":
            full_path = element.attrib.get("full-path", "")
            if full_path:
                return full_path
    raise TextbookError("The EPUB container does not identify a package file.")


def _metadata_title(package: ET.Element) -> str:
    for element in package.iter():
        if _local_name(element.tag) == "title":
            text = _clean_text("".join(element.itertext()))
            if text:
                return text
    return ""


def _manifest(package: ET.Element) -> dict[str, dict[str, str]]:
    items: dict[str, dict[str, str]] = {}
    for element in package.iter():
        if _local_name(element.tag) != "item":
            continue
        item_id = element.attrib.get("id", "")
        if item_id:
            items[item_id] = dict(element.attrib)
    return items


def _spine_ids(package: ET.Element) -> list[str]:
    ids: list[str] = []
    for element in package.iter():
        if _local_name(element.tag) == "itemref":
            item_id = element.attrib.get("idref", "")
            if item_id:
                ids.append(item_id)
    return ids


def _parse_chapter_blocks(raw: bytes, chapter_path: str) -> list[TextbookBlock]:
    text = raw.decode("utf-8", errors="replace")
    text = re.sub(r"<!DOCTYPE[^>]*>", "", text, flags=re.IGNORECASE)
    root = ET.fromstring(text)
    body = next((element for element in root.iter() if _local_name(element.tag) == "body"), root)
    blocks: list[TextbookBlock] = []
    for child in list(body):
        blocks.extend(_blocks_from_element(child, chapter_path))
    return _merge_blank_blocks(blocks)


def _blocks_from_element(element: ET.Element, chapter_path: str) -> list[TextbookBlock]:
    tag = _local_name(element.tag)
    if tag in {"script", "style"}:
        return []
    if tag == "img":
        image = _image_block(element, chapter_path)
        return [image] if image else []
    if tag == "table":
        table = _table_block(element)
        return [table] if table.rows else []
    if tag in {"p", "h1", "h2", "h3", "h4", "h5", "h6", "li"}:
        blocks: list[TextbookBlock] = []
        text = _clean_text("".join(element.itertext()))
        if text:
            blocks.append(TextbookBlock(kind=_text_kind(element), text=text))
        for child in element.iter():
            if child is element:
                continue
            if _local_name(child.tag) == "img":
                image = _image_block(child, chapter_path)
                if image:
                    blocks.append(image)
        return blocks
    blocks: list[TextbookBlock] = []
    for child in list(element):
        blocks.extend(_blocks_from_element(child, chapter_path))
    return blocks


def _image_block(element: ET.Element, chapter_path: str) -> TextbookBlock | None:
    src = element.attrib.get("src") or element.attrib.get("{http://www.w3.org/1999/xlink}href") or ""
    if not src:
        return None
    return TextbookBlock(kind="image", image_path=_resolve_href(chapter_path, src))


def _table_block(element: ET.Element) -> TextbookBlock:
    rows: list[list[str]] = []
    for row_element in element.iter():
        if _local_name(row_element.tag) != "tr":
            continue
        cells: list[str] = []
        for cell in list(row_element):
            if _local_name(cell.tag) in {"td", "th"}:
                cells.append(_clean_text("".join(cell.itertext())))
        if any(cells):
            rows.append(cells)
    return TextbookBlock(kind="table", rows=rows)


def _text_kind(element: ET.Element) -> str:
    tag = _local_name(element.tag)
    class_name = element.attrib.get("class", "")
    if tag in {"h1", "h2", "h3", "h4", "h5", "h6"}:
        return "heading"
    if any(token in class_name for token in ["chap", "part", "h1", "h2", "fm"]):
        return "heading"
    if tag == "li":
        return "list"
    return "paragraph"


def _chapter_title(blocks: list[TextbookBlock], fallback: str) -> str:
    headings = [block.text for block in blocks if block.kind == "heading" and block.text]
    if not headings:
        paragraphs = [block.text for block in blocks if block.kind == "paragraph" and block.text]
        return _shorten(paragraphs[0], 72) if paragraphs else fallback
    if len(headings) >= 2 and headings[0].lower().startswith(("chapter", "part")):
        return _shorten(f"{headings[0]}: {headings[1]}", 72)
    return _shorten(headings[0], 72)


def _resolve_href(chapter_path: str, href: str) -> str:
    clean = unquote(href.split("#", 1)[0])
    return posixpath.normpath(posixpath.join(posixpath.dirname(chapter_path), clean))


def _merge_blank_blocks(blocks: list[TextbookBlock]) -> list[TextbookBlock]:
    return [block for block in blocks if block.kind == "image" or block.rows or block.text]


def _clean_text(value: str) -> str:
    value = unescape(value).replace("\xa0", " ")
    return re.sub(r"\s+", " ", value).strip()


def _shorten(value: str, limit: int) -> str:
    if len(value) <= limit:
        return value
    return value[: limit - 1].rstrip() + "..."


def _local_name(tag: Any) -> str:
    return str(tag).split("}", 1)[-1]
