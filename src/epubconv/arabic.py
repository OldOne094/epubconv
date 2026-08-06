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


def normalize_word(text: str, strip_diacritics: bool) -> str:
    s = unicodedata.normalize("NFC", text)
    s = _TATWEEL.sub("", s)
    if strip_diacritics:
        s = _DIACRITICS.sub("", s)
    s = _ZERO_WIDTH.sub("", s)
    s = s.translate(_ALEF_TRANS)
    return " ".join(s.split())


def _group_lines_raw(words: list[OCRWord]) -> list[list[OCRWord]]:
    """Cluster word boxes into rows by vertical overlap (top-to-bottom)."""
    lines: list[list[OCRWord]] = []
    spans: list[tuple[float, float]] = []
    for word in sorted(words, key=lambda w: w.bbox[1]):
        y0, y1 = word.bbox[1], word.bbox[3]
        centre = (y0 + y1) / 2
        for i, (ly0, ly1) in enumerate(spans):
            if ly0 <= centre <= ly1:
                lines[i].append(word)
                spans[i] = (min(ly0, y0), max(ly1, y1))
                break
        else:
            lines.append([word])
            spans.append((y0, y1))
    return lines


def _order_line(words: list[OCRWord]) -> list[OCRWord]:
    """RTL (right->left) for Arabic-major lines, else LTR."""
    arabic = sum(1 for w in words if is_arabic(w.text))
    if arabic >= len(words) - arabic:
        return sorted(words, key=lambda w: w.bbox[2], reverse=True)
    return sorted(words, key=lambda w: w.bbox[0])


def build_lines(words: list[OCRWord], strip_diacritics: bool = True) -> list[TextLine]:
    """Reconstruct lines: geometry ordering + space insertion + normalization."""
    result: list[TextLine] = []
    for group in _group_lines_raw(words):
        ordered = _order_line(group)
        tokens: list[str] = []
        min_conf = 1.0
        xs0 = [w.bbox[0] for w in ordered]
        ys0 = [w.bbox[1] for w in ordered]
        xs1 = [w.bbox[2] for w in ordered]
        ys1 = [w.bbox[3] for w in ordered]
        for w in ordered:
            tokens.append(normalize_word(w.text, strip_diacritics))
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
    result.sort(key=lambda ln: ln.bbox[1])
    return result