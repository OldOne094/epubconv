"""Unit tests for OCR word filtering (no paddle, no network)."""

import numpy as np

from epubconv.ocr import OcrEngine, _STRIP_ASPECT


def _run_with_words(engine: OcrEngine, words: list[tuple[list[list[float]], str, float]]):
    """Drive OcrEngine.run()'s filtering logic with a fake predict() result.

    Returns the list of OCRWord produced from `words`, where each entry is
    (poly, text, score) exactly like PaddleOCR emits.
    """
    engine._load = lambda: None  # bypass paddle init
    rec_texts = [t for _, t, _ in words]
    rec_scores = [s for _, _, s in words]
    rec_polys = [p for p, _, _ in words]

    class _Page:
        def get(self, key, default=None):
            return {"rec_texts": rec_texts, "rec_scores": rec_scores, "rec_polys": rec_polys}.get(key, default)

    engine._engine = type("Fake", (), {"predict": lambda self, img: [_Page()]})()

    import numpy as _np

    # The engine only consumes numpy polys; reuse the same flow as run().
    img = _np.zeros((10, 10, 3), dtype=_np.uint8)
    return engine.run(img)


def test_vertical_margin_strip_is_dropped():
    engine = OcrEngine()
    words = _run_with_words(
        engine,
        [
            ([[20, 10], [70, 10], [70, 350], [20, 350]], "Uq① :02L", 0.52),  # strip, w=50 h=340, r=6.8
        ],
    )
    assert words == []


def test_normal_arabic_word_is_kept():
    engine = OcrEngine()
    words = _run_with_words(
        engine,
        [
            ([[200, 300], [800, 300], [800, 360], [200, 360]], "جميع الحقوق محفوظة", 0.96),  # w=600 h=60
        ],
    )
    assert len(words) == 1
    assert words[0].text == "جميع الحقوق محفوظة"


def test_borderline_ratio_is_kept():
    engine = OcrEngine()
    # ratio exactly at the threshold boundary (h/w == 2.5) must be dropped;
    # just below (2.4) must be kept.
    kept = _run_with_words(
        engine,
        [
            ([[0, 0], [100, 0], [100, 240], [0, 240]], "ت", 0.9),  # w=100 h=240 r=2.4
        ],
    )
    assert len(kept) == 1
    dropped = _run_with_words(
        engine,
        [
            ([[0, 0], [100, 0], [100, 250], [0, 250]], "ش", 0.9),  # r=2.5
        ],
    )
    assert dropped == []


def test_strip_aspect_constant_is_sane():
    # Document the calibrated value; guards against accidental retuning.
    assert _STRIP_ASPECT == 2.5
