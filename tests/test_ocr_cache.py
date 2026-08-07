"""Unit tests for OCR caching + parallel page OCR (no paddle required)."""

import json

import numpy as np
import pytest

from epubconv.models import OCRWord
from epubconv.ocr import words_from_json, words_to_json


def test_words_roundtrip():
    words = [OCRWord(text="مرحبا", bbox=(1.0, 2.0, 3.0, 4.0), conf=0.98)]
    data = words_to_json(words)
    back = words_from_json(json.loads(json.dumps(data)))
    assert back == words


def test_ocr_all_serves_from_cache(tmp_path):
    from epubconv.pipeline import _ocr_all

    cache = tmp_path / "cache"
    cache.mkdir()
    for i in range(3):
        (cache / f"ocr_page_{i:05d}.json").write_text(
            json.dumps(words_to_json([OCRWord(text=f"كلمة{i}", bbox=(0, 0, 1, 1), conf=0.9)])),
            encoding="utf-8",
        )
    pages = _ocr_all(
        [np.zeros((8, 8, 3), dtype=np.uint8)] * 3,
        lang="ar",
        use_gpu=False,
        min_conf=0.6,
        workers=1,
        cache_dir=cache,
    )
    assert len(pages) == 3
    assert [w.text for p in pages for w in p] == ["كلمة0", "كلمة1", "كلمة2"]


def test_ocr_all_reports_progress_per_page(tmp_path):
    from epubconv.pipeline import _ocr_all

    cache = tmp_path / "cache"
    cache.mkdir()
    for i in range(3):
        (cache / f"ocr_page_{i:05d}.json").write_text(
            json.dumps(words_to_json([OCRWord(text=f"كلمة{i}", bbox=(0, 0, 1, 1), conf=0.9)])),
            encoding="utf-8",
        )
    seen: list[tuple[int, int]] = []
    pages = _ocr_all(
        [np.zeros((8, 8, 3), dtype=np.uint8)] * 3,
        lang="ar",
        use_gpu=False,
        min_conf=0.6,
        workers=1,
        cache_dir=cache,
        on_page=lambda done, total: seen.append((done, total)),
    )
    assert len(pages) == 3
    assert seen == [(1, 3), (2, 3), (3, 3)]  # progress fires even from cache
