"""Stage 4: Arabic text reconstruction & normalization.

Fixes the "merged Arabic words" problem deterministically: every separately
detected word box is a distinct Arabic token, so we re-insert a space between
boxes on the same baseline (never guessing splits inside a glued token -> no
hallucination). Also normalizes common OCR letter variants.
"""

from __future__ import annotations

import re
import unicodedata

from .models import OCRWord, TextLine

_ARABIC = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]")
_DIACRITICS = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u08D3-\u08FF]")
_ZERO_WIDTH = re.compile(r"[\u200B-\u200F\u202A-\u202E\u2060-\u206F\uFEFF]")
_TATWEEL = re.compile(r"[\u0640\u0654\u0655\u0656]")
_ALEF_TRANS = str.maketrans(
    {"آ": "ا", "أ": "ا", "إ": "ا", "ٱ": "ا", "ٲ": "ا", "ٳ": "ا", "ى": "ي", "ٸ": "ي", "ٻ": "ب"}
)


def is_arabic(text: str) -> bool:
    letters = [c for c in text if c.isalnum()]
    if not letters:
        return False
    arab = [c for c in letters if _ARABIC.match(c)]
    return len(arab) / len(letters) >= 0.5


def normalize_word(text: str, strip_diacritics: bool, split_glued: bool = False) -> str:
    s = unicodedata.normalize("NFC", text)
    s = _TATWEEL.sub("", s)
    if strip_diacritics:
        s = _DIACRITICS.sub("", s)
    s = _ZERO_WIDTH.sub("", s)
    s = s.translate(_ALEF_TRANS)
    s = " ".join(s.split())
    if split_glued:
        s = split_glued_arabic(s)
    return s


# Common Arabic proclitic particles. Splitting a merged token is inherently
# risky (a standalone word like "كلمة" must never become "ك لمة"), so we only
# ever detach the SINGLE unambiguous clitic pattern: one of the one-letter
# proclitics (ب و ف ك ل) glued directly onto the definite article "ال" +
# a noun (e.g. "باليوم" -> "ب اليوم", "بالعكس" -> "ب العكس"). A real standalone
# Arabic word never has this shape, so this repair cannot invent a split.
_GLUED_RULE = re.compile(r"^([بوفكل])(ال.+)")


def split_glued_arabic(token: str) -> str:
    """Deterministically detach the one safe clitic pattern, if present.

    Only the single-letter proclitic + definite-article-noun shape is treated
    (e.g. "باليوم" -> "ب اليوم", "بالعكس" -> "ب العكس"). Any other merges are
    left verbatim because no safe, unambiguous split point exists — this is a
    repair of a known function morpheme, never a guessed word boundary.
    """
    if not token or len(token) < 5 or " " in token:
        return token
    m = _GLUED_RULE.match(token)
    if m and len(m.group(2)) >= 4:
        return f"{m.group(1)} {m.group(2)}"
    return token


def _group_lines_raw(words: list[OCRWord]) -> list[list[OCRWord]]:
    """Cluster word boxes into rows (top-to-bottom) by vertical-overlap ratio.

    A word joins an existing row when the overlap with that row covers at least
    half of the word's own height. This is more robust than the old
    center-inside-span rule: a small word sitting halfway between two rows is no
    longer silently swallowed by whichever span happens to contain its center.
    """
    lines: list[list[OCRWord]] = []
    spans: list[tuple[float, float]] = []
    for word in sorted(words, key=lambda w: w.bbox[1]):
        y0, y1 = word.bbox[1], word.bbox[3]
        h = (y1 - y0) or 1.0
        best: int | None = None
        best_ratio = 0.0
        for i, (ly0, ly1) in enumerate(spans):
            ov = min(y1, ly1) - max(y0, ly0)
            if ov > 0:
                line_h = (ly1 - ly0) or 1.0
                ratio = ov / min(h, line_h)
                if ratio > best_ratio:
                    best_ratio, best = ratio, i
        if best is not None and best_ratio >= 0.5:
            lines[best].append(word)
            spans[best] = (min(ly0, y0), max(ly1, y1))
        else:
            lines.append([word])
            spans.append((y0, y1))
    return lines


def _cluster_columns(words: list[OCRWord]) -> list[list[OCRWord]]:
    """Split a page into reading columns via horizontal white-gap analysis.

    A column boundary is a vertical run of empty pixels wider than ~1.5x the
    median word width (a real gutter, not the small inter-word gaps inside a
    justified line). Columns are returned in reading order: right-to-left for
    Arabic-major pages, else left-to-right. Single-column pages yield one group
    unchanged.
    """
    if not words:
        return []
    n = int(max(w.bbox[2] for w in words)) + 4
    occ = bytearray(n)
    for w in words:
        x0 = max(0, int(w.bbox[0]))
        x1 = min(n - 1, int(w.bbox[2]))
        for x in range(x0, x1 + 1):
            occ[x] = 1
    widths = sorted((w.bbox[2] - w.bbox[0]) for w in words)
    median_w = widths[len(widths) // 2] if widths else 0.0
    sep = max(median_w * 1.5, 24.0)
    cuts: list[int] = [0]
    i = 0
    while i < n:
        if occ[i] == 0:
            j = i
            while j < n and occ[j] == 0:
                j += 1
            if (j - i) >= sep:
                cuts.append(i + (j - i) // 2)
            i = j
        else:
            i += 1
    cuts.append(n)
    cols: list[list[OCRWord]] = []
    for k in range(len(cuts) - 1):
        lo, hi = cuts[k], cuts[k + 1]
        group = [w for w in words if lo <= (w.bbox[0] + w.bbox[2]) / 2 < hi]
        if group:
            cols.append(group)
    if len(cols) <= 1:
        return cols or [[]]
    arabic_total = sum(1 for w in words if is_arabic(w.text))
    # reading order: RTL pages start at the rightmost column
    key = (lambda g: -min((w.bbox[0] for w in g), default=0.0)) if arabic_total * 2 >= len(words) else \
        (lambda g: min((w.bbox[0] for w in g), default=0.0))
    cols.sort(key=key)
    return cols


def _order_line(words: list[OCRWord]) -> list[OCRWord]:
    """RTL (right->left) for Arabic-major lines, else LTR."""
    arabic = sum(1 for w in words if is_arabic(w.text))
    if arabic >= len(words) - arabic:
        return sorted(words, key=lambda w: w.bbox[2], reverse=True)
    return sorted(words, key=lambda w: w.bbox[0])


def build_lines(words: list[OCRWord], strip_diacritics: bool = True, split_glued: bool = False) -> list[TextLine]:
    """Reconstruct lines: column detection -> geometry rows -> RTL order +
    space insertion + normalization. Lines are emitted in reading order
    (column-major, top-to-bottom within each column), not globally re-sorted by
    y, so multi-column pages read column-by-column instead of interleaving.
    """
    result: list[TextLine] = []
    for col in _cluster_columns(words):
        for group in _group_lines_raw(col):
            ordered = _order_line(group)
            tokens: list[str] = []
            min_conf = 1.0
            xs0 = [w.bbox[0] for w in ordered]
            ys0 = [w.bbox[1] for w in ordered]
            xs1 = [w.bbox[2] for w in ordered]
            ys1 = [w.bbox[3] for w in ordered]
            for w in ordered:
                tokens.append(normalize_word(w.text, strip_diacritics, split_glued))
                min_conf = min(min_conf, w.conf)
            text = " ".join(t for t in tokens if t)
            result.append(
                TextLine(
                    words=ordered,
                    bbox=(min(xs0), min(ys0), max(xs1), max(ys1)),
                    text=text,
                    min_conf=min_conf,
                )
            )
    return result