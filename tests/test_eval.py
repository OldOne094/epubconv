"""Unit tests for R1: WER evaluation against a golden corpus (no paddle required)."""

import json

from epubconv.eval import (
    evaluate,
    load_golden,
    load_page_words,
    normalize_tokens,
    ocr_words_to_tokens,
    save_report,
    wer,
    word_levenshtein,
)
from epubconv.models import OCRWord


def _ocrw(text):
    return OCRWord(text=text, bbox=(0, 0, 1, 1), conf=0.9)


def test_load_golden(tmp_path):
    p = tmp_path / "g.json"
    p.write_text('{"0": "مرحبا بك", "1": "نص ثان"}', encoding="utf-8")
    assert load_golden(p) == {0: "مرحبا بك", 1: "نص ثان"}


def test_normalize_tokens():
    assert normalize_tokens("أحمد   بك  ") == ["احمد", "بك"]
    assert normalize_tokens("") == []


def test_word_levenshtein():
    assert word_levenshtein([], []) == 0
    assert word_levenshtein(["أ", "ب"], ["أ", "ب"]) == 0
    assert word_levenshtein(["أ", "ب"], ["أ"]) == 1


def test_wer_perfect():
    assert wer(["مرحبا", "بك"], ["مرحبا", "بك"]) == 0.0


def test_wer_merged_token_is_fully_penalized():
    # reference has two words, engine glued them into one token -> full cost
    assert wer(["مرحبابك"], ["مرحبا", "بك"]) == 1.0


def test_wer_split_is_better_than_glued():
    ref = ["مرحبا", "بك"]
    glued = wer(["مرحبابك"], ref)
    split = wer(["مرحبا", "بك"], ref)
    assert glued > split and split == 0.0


def test_ocr_words_to_tokens_keeps_glued_tokens_whole():
    toks = ocr_words_to_tokens([_ocrw("مرحبابك")])
    assert toks == ["مرحبابك"]


def test_evaluate_end_to_end(tmp_path):
    cache = tmp_path / "c"
    cache.mkdir()
    (cache / "ocr_page_00000.json").write_text(
        json.dumps(
            [
                {"text": "مرحبا", "bbox": [0, 0, 1, 1], "conf": 0.9},
                {"text": "بك", "bbox": [0, 0, 1, 1], "conf": 0.9},
            ]
        ),
        encoding="utf-8",
    )
    # page 1: only one detected token though reference has two words
    (cache / "ocr_page_00001.json").write_text(
        json.dumps([{"text": "مرحبا", "bbox": [0, 0, 1, 1], "conf": 0.9}]),
        encoding="utf-8",
    )
    golden = tmp_path / "g.json"
    golden.write_text('{"0": "مرحبا بك", "1": "مرحبا بك"}', encoding="utf-8")

    res = evaluate(load_golden(golden), load_page_words(cache))
    assert res["pages"][0]["wer"] == 0.0
    assert res["pages"][1]["wer"] == 0.5  # one insertion
    assert res["micro_wer"] == 0.25  # (0*2 + 1*2) / 4


def test_missing_and_extra_pages(tmp_path):
    cache = tmp_path / "c"
    cache.mkdir()
    (cache / "ocr_page_00007.json").write_text(
        json.dumps([{"text": "زائد", "bbox": [0, 0, 1, 1], "conf": 0.9}]),
        encoding="utf-8",
    )
    res = evaluate({0: "مرحبا بك"}, load_page_words(cache))
    # page 0 is in golden but missing from cache -> all reference words are errors
    assert res["pages"][0]["wer"] == 1.0
    # page 7 is in cache but not in golden -> excluded from WER, listed as extra
    assert res["extra_pages"] == [7]
    assert res["micro_wer"] == 1.0


def test_save_report(tmp_path):
    res = evaluate({0: "مرحبا بك"}, {0: [_ocrw("مرحبا"), _ocrw("بك")]})
    base = tmp_path / "rep"
    save_report(res, base)
    assert base.with_suffix(".json").exists()
    assert base.with_suffix(".html").exists()
    assert "micro_wer" in base.with_suffix(".json").read_text(encoding="utf-8")
    assert base.with_suffix(".html").read_text(encoding="utf-8").startswith("<!DOCTYPE html>")
