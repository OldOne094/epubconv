"""Stage 5: structure & confidence gating (deterministic heuristics).

Groups OCR lines into paragraphs, detects headings via typographic cues
(font-size ratio / centering / shortness), splits chapters, and records every
low-confidence word into the review report. Nothing is invented.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path

import cv2
import numpy as np

from .arabic import build_lines
from .models import Chapter, Document, Flagged, OCRWord, Paragraph, TextLine

log = logging.getLogger(__name__)


def build_document(
    ocr_pages: list[list[OCRWord]],
    page_images: list[np.ndarray],
    min_conf: float = 0.6,
    debug_dir: Path | None = None,
    strip_diacritics: bool = True,
    book_title: str | None = None,
    author: str | None = None,
) -> Document:
    """Assemble paragraphs/chapters across pages; collect flagged low-conf words."""
    paragraphs: list[Paragraph] = []
    flagged_all: list[Flagged] = []
    for page_idx, words in enumerate(ocr_pages):
        if not words:
            continue
        lines = build_lines(words, strip_diacritics)
        page_w, page_h = page_images[page_idx].shape[1], page_images[page_idx].shape[0]
        body_h = _body_height(lines)
        paras, flagged = _layout_page(lines, page_w, body_h, min_conf, page_idx, debug_dir, page_images[page_idx])
        paragraphs.extend(paras)
        flagged_all.extend(flagged)
        log.info("page %d: %d lines -> %d paragraphs", page_idx + 1, len(lines), len(paras))

    chapters = _group_chapters(paragraphs)
    title = book_title or (chapters[0].title if chapters else "")
    log.info("structure: %d chapters, %d flagged words", len(chapters), len(flagged_all))
    return Document(title=title, author=author or "", chapters=chapters, flagged=flagged_all)


def _body_height(lines: list[TextLine]) -> float:
    """Robust body-line height: the 75th percentile of line heights. Pure-median
    is dragged down by assorted tiny lines (single glyphs, punctuation), which
    would make ordinary body lines look oversized and split chapters."""
    heights = sorted(ln.height for ln in lines if ln.height > 0)
    if not heights:
        return 0.0
    return float(heights[min(len(heights) - 1, int(len(heights) * 0.75))])


def _line_kind(ln: TextLine, body_h: float, page_w: float, gap: float = 0.0, is_first: bool = False) -> str:
    """Heuristic heading detector, deliberately conservative.

    Body dialogue lines in Arabic novels are often centered and short, so being
    centered/short alone is NOT treated as a heading (it fragmented the book
    into hundreds of bogus chapters). A line is only a chapter heading when it
    is visibly larger than the body font (measured on the page's own scale) and
    short. A ratio >> body is almost always `build_lines` having merged several
    rows into one box, so it is excluded too.

    A second, more reliable channel for this edition's section titles: the
    first line of a page, short and horizontally centered, with a large empty
    gap below it (the printed page leaves a big margin around the title).
    Dialogue lines that start a page sit flush right (far from center) and are
    immediately followed by more text, so they never match.
    """
    if body_h <= 0 or not ln.text:
        return "body"
    chars = len(ln.text.replace(" ", ""))
    cx = (ln.bbox[0] + ln.bbox[2]) / 2
    centered = abs(cx - page_w / 2) <= 0.15 * page_w
    big_gap = gap > (2.5 * max(ln.height, 1))
    if is_first and 1 <= chars <= 12 and centered and big_gap:
        return "heading1"
    ratio = ln.height / body_h
    if not 1.4 <= ratio <= 2.2:
        return "body"
    if not 1 <= chars <= 30:
        return "body"
    if not centered:
        return "body"
    return "heading1"


def _should_skip(text: str) -> bool:
    """True for lines that are not reading content: page numbers, symbols,
    digits (latin or Arabic-Indic ٠-٩ / Eastern ۰-۹), and watermarks/handles
    (e.g. Telegram). Prevents them from becoming bogus chapter headings or
    paragraph text. Also strips the trailing page-number fragment when OCR
    glues a lone digit onto the end of a real line."""
    t = text.strip()
    if not t:
        return True
    if re.fullmatch(r"[\dW_٠-٩۰-۹\s]+", t):  # bare page number / symbol
        return True
    # A page number misread with Latin look-alikes (V=7, O=0) as a standalone
    # short token, e.g. "V.", "V٨", "O." — common for decorative folio digits.
    if re.fullmatch(r"[A-Za-zO0W][\dW٠-٩۰-۹\.]*", t) and t[0].isalpha():
        return True
    low = t.lower()
    return any(k in low for k in ("t.me", "telegram", "www.", ".com/", "@"))


def _layout_page(
    lines: list[TextLine],
    page_w: float,
    body_h: float,
    min_conf: float,
    page_idx: int,
    debug_dir: Path | None,
    page_img: np.ndarray,
) -> tuple[list[Paragraph], list[Flagged]]:
    paragraphs: list[Paragraph] = []
    flagged: list[Flagged] = []
    cur_lines: list[TextLine] = []
    cur_flagged: list[Flagged] = []

    def flush():
        nonlocal cur_lines, cur_flagged
        if cur_lines:
            paragraphs.append(Paragraph(lines=cur_lines, kind=cur_kind, flagged=cur_flagged))
        cur_lines = []
        cur_flagged = []

    cur_kind = "body"
    for i, ln in enumerate(lines):
        if _should_skip(ln.text):
            continue
        gap = ln.bbox[1] - lines[i - 1].bbox[3] if i > 0 else 0.0
        gap_to_next = lines[i + 1].bbox[1] - ln.bbox[3] if i + 1 < len(lines) else float("inf")
        kind = _line_kind(ln, body_h, page_w, gap=gap_to_next if i == 0 else gap, is_first=(i == 0))
        gap_break = gap > (0.9 * body_h if body_h else 30)
        if cur_lines and not (kind == "body" and cur_kind == "body" and not gap_break):
            flush()
            cur_kind = kind
        elif not cur_lines:
            cur_kind = kind
        cur_lines.append(ln)

        for w in ln.words:
            if w.conf < min_conf:
                crop = _save_crop(page_img, w.bbox, debug_dir, page_idx, len(flagged)) if debug_dir else None
                flagged.append(Flagged(page=page_idx + 1, text=w.text, conf=w.conf, bbox=w.bbox, crop_path=crop))
    flush()
    return paragraphs, flagged


def _group_chapters(paragraphs: list[Paragraph]) -> list[Chapter]:
    chapters: list[Chapter] = []
    current: Chapter | None = None
    counter = 0
    for para in paragraphs:
        if para.kind.startswith("heading"):
            counter += 1
            current = Chapter(title=para.text or f"فصل {counter}")
            chapters.append(current)
        elif current is None:
            current = Chapter(title="مقدمة")
            chapters.append(current)
            current.paragraphs.append(para)
        else:
            current.paragraphs.append(para)
    return chapters


def _save_crop(page_img: np.ndarray, bbox, debug_dir: Path, page_idx: int, idx: int) -> str | None:
    x0, y0, x1, y1 = [int(round(v)) for v in bbox]
    h, w = page_img.shape[:2]
    x0, y0 = max(x0, 0), max(y0, 0)
    x1, y1 = min(x1, w), min(y1, h)
    crop = page_img[y0:y1, x0:x1]
    if crop.size == 0:
        return None
    path = debug_dir / f"flag_p{page_idx + 1}_{idx + 1:03d}.png"
    cv2.imwrite(str(path), crop)
    return str(path)
