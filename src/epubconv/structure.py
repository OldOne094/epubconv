"""Stage 5: structure & confidence gating (deterministic heuristics).

Groups OCR lines into paragraphs, detects headings via typographic cues
(font-size ratio / centering / shortness), splits chapters, and records every
low-confidence word into the review report. Nothing is invented.
"""

from __future__ import annotations

import logging
import re
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

from .arabic import build_lines
from .models import Chapter, Document, Flagged, OCRWord, Paragraph, TextLine

log = logging.getLogger(__name__)

# Ordinal section titles (e.g. "الفصل الأول", "الباب ٣"). These are often the
# SAME body size as the surrounding text, so the size-ratio channel misses them;
# the pattern is a deterministic, safe extra signal.
_NUMBERED_HEADING = re.compile(
    r"^(الفصل|الباب|القسم|المبحث|الجزء)\s+"
    r"(الاول|الثاني|الثالث|الرابع|الخامس|السادس|السابع|الثامن|التاسع|العاشر|"
    r"احد|ثان|ثالث|رابع|خامس|سادس|سابع|ثامن|تاسع|عاشر|[0-9٠-٩]+)$"
)


def build_document(
    ocr_pages: list[list[OCRWord]],
    page_images: list[np.ndarray],
    min_conf: float = 0.6,
    debug_dir: Path | None = None,
    strip_diacritics: bool = True,
    split_glued: bool = False,
    book_title: str | None = None,
    author: str | None = None,
) -> Document:
    """Assemble paragraphs/chapters across pages; collect flagged low-conf words.

    Running headers (e.g. the book title repeated at the top of every page) are
    detected once across all pages and excluded, so they never become bogus
    headings or paragraph text.
    """
    all_lines: list[list[TextLine]] = [
        build_lines(words, strip_diacritics, split_glued) if words else [] for words in ocr_pages
    ]
    page_heights = [img.shape[0] for img in page_images]
    headers = _detect_running_headers(all_lines, page_heights)

    paragraphs: list[Paragraph] = []
    para_pages: list[int] = []
    flagged_all: list[Flagged] = []
    for page_idx, lines in enumerate(all_lines):
        if not lines:
            continue
        page_w = page_images[page_idx].shape[1]
        page_h = page_images[page_idx].shape[0]
        body_h = _body_height(lines)
        gap_scale = _body_gap(lines)
        paras, flagged = _layout_page(
            lines,
            page_w,
            page_h,
            body_h,
            gap_scale,
            min_conf,
            page_idx,
            debug_dir,
            page_images[page_idx],
            headers,
        )
        paragraphs.extend(paras)
        para_pages.extend([page_idx] * len(paras))
        flagged_all.extend(flagged)
        log.info("page %d: %d lines -> %d paragraphs", page_idx + 1, len(lines), len(paras))

    paragraphs, _ = _merge_across_pages(paragraphs, para_pages)

    chapters = _group_chapters(paragraphs)
    title = book_title or (chapters[0].title if chapters else "")
    log.info("structure: %d chapters, %d flagged words, %d running headers", len(chapters), len(flagged_all), len(headers))
    return Document(title=title, author=author or "", chapters=chapters, flagged=flagged_all)


# Sentence-terminating punctuation. A page whose last narrative line STILL ends
# with one of these is (almost certainly) a complete paragraph of its own; a
# page that ends otherwise is mid-paragraph and should flow on to the next page.
_STRONG_END = re.compile(r"[.؟!؛:»\u201d”]+\s*$")


def _is_paragraph_complete(text: str) -> bool:
    """True when a paragraph looks finished (ends with strong punctuation)."""
    return bool(_STRONG_END.search(text.strip()))


def _merge_across_pages(
    paragraphs: list[Paragraph], para_pages: list[int]
) -> tuple[list[Paragraph], list[int]]:
    """Join body paragraphs that continue across a page boundary.

    Each page lays out its lines independently and flushes its trailing
    paragraph at the page edge, so a paragraph that flows from the foot of one
    page to the head of the next becomes two spaced-out paragraphs in the EPUB —
    meaningless in a reflowable format. We re-join them when the previous page
    ends mid-paragraph (no terminal punctuation) and the next page opens with a
    plain body paragraph on the immediately following page. Headings, isolated
    pages, and genuinely finished paragraphs are never touched.
    """
    merged: list[Paragraph] = []
    merged_pages: list[int] = []
    i = 0
    n = len(paragraphs)
    while i < n:
        para = paragraphs[i]
        page = para_pages[i]
        nxt_ok = (
            i + 1 < n
            and para_pages[i + 1] == page + 1
            and para.kind == "body"
            and paragraphs[i + 1].kind == "body"
            and not _is_paragraph_complete(para.text)
        )
        if nxt_ok:
            nxt = paragraphs[i + 1]
            para.lines.extend(nxt.lines)
            para.flagged.extend(nxt.flagged)
            merged.append(para)
            merged_pages.append(page)
            i += 2
        else:
            merged.append(para)
            merged_pages.append(page)
            i += 1
    return merged, merged_pages


def _detect_running_headers(
    all_lines: list[list[TextLine]], page_heights: list[int], band: float = 0.12
) -> set[str]:
    """Texts that repeat in the top/bottom edge band of many pages = running
    headers / folio labels, not reading content. Requires at least 3 pages."""
    top: Counter = Counter()
    bot: Counter = Counter()
    n_pages = 0
    for lines, height in zip(all_lines, page_heights):
        if not lines or height <= 0:
            continue
        n_pages += 1
        for ln in lines:
            t = ln.text.strip()
            if not t:
                continue
            cy = (ln.bbox[1] + ln.bbox[3]) / 2 / height
            if cy < band:
                top[t] += 1
            elif cy > 1 - band:
                bot[t] += 1
    if n_pages < 3:
        return set()
    thr = max(3, int(n_pages * 0.5))
    return {t for t, c in top.items() if c >= thr} | {t for t, c in bot.items() if c >= thr}


def _in_edge_band(ln: TextLine, page_h: float, band: float = 0.12) -> bool:
    if page_h <= 0:
        return False
    cy = (ln.bbox[1] + ln.bbox[3]) / 2 / page_h
    return cy < band or cy > 1 - band


def _body_height(lines: list[TextLine]) -> float:
    """Robust body-line height: median after trimming outliers.

    Pure percentile is dragged by assorted tiny lines (single glyphs) or the
    occasional taller-than-body heading that leaked into the sample set. We take
    the median, then re-median only the heights within 0.5x..2x of it, which
    tracks the true body font whether the page is all-body or starts with a
    large chapter heading.
    """
    heights = sorted(ln.height for ln in lines if ln.height > 0)
    if not heights:
        return 0.0
    med = heights[len(heights) // 2]
    kept = [v for v in heights if med * 0.5 <= v <= med * 2.0] or heights
    return float(kept[len(kept) // 2])


def _body_gap(lines: list[TextLine]) -> float | None:
    """Median baseline-to-top gap between consecutive body lines on the page.

    Used to make paragraph breaks adaptive: a gap is a real paragraph separator
    only when it is markedly larger than how the page normally spaces lines.
    Returns None when there is not enough evidence to infer a natural spacing.
    """
    gaps = []
    for i in range(1, len(lines)):
        g = lines[i].bbox[1] - lines[i - 1].bbox[3]
        if g > 0 and g < (lines[i - 1].height * 2.5):
            gaps.append(g)
    if not gaps:
        return None
    s = sorted(gaps)
    return float(s[len(s) // 2])


def _gap_threshold(body_h: float, gap_scale: float | None) -> float:
    """Paragraph-break gap: the larger of the body-based and the adaptive bound."""
    body_based = 0.9 * body_h if body_h else 30.0
    adaptive = 1.8 * (gap_scale or 0.0)
    return max(body_based, adaptive)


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

    A third channel: ordinal section titles ("الفصل الأول", "الباب ٣") are
    recognized by pattern even when typeset at body size.
    """
    if body_h <= 0 or not ln.text:
        return "body"
    chars = len(ln.text.replace(" ", ""))
    cx = (ln.bbox[0] + ln.bbox[2]) / 2
    centered = abs(cx - page_w / 2) <= 0.15 * page_w
    big_gap = gap > (2.5 * max(ln.height, 1))
    if is_first and 1 <= chars <= 12 and centered and big_gap:
        return "heading1"
    if _NUMBERED_HEADING.match(ln.text) and 1 <= chars <= 40:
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
    # decorative ornament / rule / bullet line with no word characters at all
    if re.fullmatch(r"[\W_\s؛،.:؛؟!«»\-–—…•◆☆°]+", t):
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
    page_h: float,
    body_h: float,
    gap_scale: float | None,
    min_conf: float,
    page_idx: int,
    debug_dir: Path | None,
    page_img: np.ndarray,
    skip_texts: set[str] | None = None,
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
    gap_thr = _gap_threshold(body_h, gap_scale)
    skip_texts = skip_texts or set()
    for i, ln in enumerate(lines):
        if _should_skip(ln.text):
            continue
        if ln.text.strip() in skip_texts and _in_edge_band(ln, page_h):
            continue
        gap = ln.bbox[1] - lines[i - 1].bbox[3] if i > 0 else 0.0
        gap_to_next = lines[i + 1].bbox[1] - ln.bbox[3] if i + 1 < len(lines) else float("inf")
        kind = _line_kind(ln, body_h, page_w, gap=gap_to_next if i == 0 else gap, is_first=(i == 0))
        gap_break = gap > gap_thr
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
