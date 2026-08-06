"""End-to-end integration tests. Marked `integration`, skipped if PaddleOCR or
the Arabic fixture font is unavailable. These exercise the full CLI path."""

import importlib.util
import pytest

from fixtures import render_page, sample_book

HAS_PADDLE = importlib.util.find_spec("paddle") is not None

pytestmark = pytest.mark.skipif(not HAS_PADDLE, reason="paddleocr not installed")


@pytest.mark.integration
def test_ocr_returns_arabic_words(tmp_path):
    from epubconv.arabic import is_arabic
    from epubconv.ocr import OcrEngine
    from epubconv.preprocess import preprocess

    img = render_page(sample_book(), font_size=40)
    words = OcrEngine(lang="ar").run(preprocess(img))
    assert words, "expected at least one recognized word"
    joined = " ".join(w.text for w in words)
    assert is_arabic(joined)


@pytest.mark.integration
def test_full_cli_books(tmp_path):
    from epubconv.cli import main

    # multi-page book, one page per chapter-ish block
    img = render_page(sample_book(), font_size=40)
    src = tmp_path / "book.png"
    img.save(src)
    out = tmp_path / "book.epub"
    dbg = tmp_path / "debug"
    code = main(
        [
            "--input", str(src),
            "--output", str(out),
            "--debug-dir", str(dbg),
        ]
    )
    assert code == 0
    assert out.exists()
    from epubconv.epub_builder import validate_epub

    assert validate_epub(out) == []


@pytest.mark.integration
def test_full_cli_parallel_with_resume(tmp_path):
    """Parallel OCR (workers=2) + per-page cache; a second run must reuse cache."""
    from epubconv.pipeline import convert

    img = render_page(sample_book(), font_size=40)
    src = tmp_path / "book2.png"
    img.save(src)
    out = tmp_path / "book2.epub"
    cache = tmp_path / "cache"

    result = convert(input_path=src, output_path=out, workers=2, cache_dir=cache)
    assert result.epub_path.exists()
    cached = list(cache.glob("ocr_page_*.json"))
    assert cached, "expected cached per-page OCR files"

    cache_mtime = max(f.stat().st_mtime for f in cached)
    out.unlink()
    result = convert(input_path=src, output_path=out, workers=2, cache_dir=cache)
    assert result.epub_path.exists()
    assert all(f.stat().st_mtime <= cache_mtime for f in cache.glob("ocr_page_*.json")), (
        "resume run must not re-OCR cached pages"
    )