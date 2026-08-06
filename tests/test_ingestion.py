"""Unit tests for photo/cover page detection (no paddle, no network)."""

from pathlib import Path

from PIL import Image

from epubconv.ingestion import is_photo_page


def _text_like_page() -> Image.Image:
    img = Image.new("RGB", (1200, 1600), "white")
    return img


def _photo_like_page() -> Image.Image:
    img = Image.new("RGB", (1200, 1600), (40, 80, 160))
    return img


def test_plain_text_page_is_not_photo():
    assert is_photo_page(_text_like_page()) is False


def test_saturated_cover_page_is_photo():
    assert is_photo_page(_photo_like_page()) is True


def test_photo_detection_ratio_untouched_by_rasterization(tmp_path):
    # sanity: detection is pure (no side effects on the image object)
    img = _photo_like_page()
    before = img.size
    is_photo_page(img)
    assert img.size == before
