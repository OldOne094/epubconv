"""Unit tests for R4: report -> human edit -> regenerate (no paddle required)."""

import json
from pathlib import Path

from epubconv.models import OCRWord
from epubconv.pipeline import write_report
from epubconv.review import (
    apply_review,
    build_review_file,
    export_document,
    import_document,
    write_changes_report,
)
from epubconv.structure import build_document


def _doc():
    import numpy as np

    return build_document(
        ocr_pages=[
            [OCRWord("┘à╪┤┘â┘ê┘â", (0, 0, 1, 1), 0.3), OCRWord("╪│┘ä┘è┘à", (2, 0, 3, 1), 0.9), OCRWord("╪½╪º┘ä╪½╪⌐", (4, 0, 5, 1), 0.9)]
        ],
        page_images=[np.zeros((8, 8, 3), dtype=np.uint8)],
        min_conf=0.6,
    )


def test_export_import_roundtrip_preserves_text():
    data = export_document(_doc())
    back = import_document(data)
    # same normalized words in same order
    w0 = [w.text for ch in back.chapters for p in ch.paragraphs for ln in p.lines for w in ln.words]
    orig = [w.text for ch in _doc().chapters for p in ch.paragraphs for ln in p.lines for w in ln.words]
    assert w0 == orig
    # every exported word has text_corrected equal to text
    for cj in data["chapters"]:
        for pj in cj["paragraphs"]:
            for lj in pj["lines"]:
                for wd in lj["words"]:
                    assert wd["text_corrected"] == wd["text"]


def test_apply_review_uses_corrected_word_and_tracks_change():
    data = export_document(_doc())
    # fix the low-confidence "┘à╪┤┘â┘ê┘â" word
    data["chapters"][0]["paragraphs"][0]["lines"][0]["words"][0]["text_corrected"] = "┘ê╪º╪╢╪¡"
    doc, changes = apply_review(data)
    assert len(changes) == 1
    assert changes[0]["original"] == "┘à╪┤┘â┘ê┘â"
    assert changes[0]["corrected"] == "┘ê╪º╪╢╪¡"
    words = [w.text for ch in doc.chapters for p in ch.paragraphs for ln in p.lines for w in ln.words]
    assert "┘ê╪º╪╢╪¡" in words and "┘à╪┤┘â┘ê┘â" not in words


def test_apply_review_empty_corrected_deletes_word():
    data = export_document(_doc())
    data["chapters"][0]["paragraphs"][0]["lines"][0]["words"][0]["text_corrected"] = ""
    doc, changes = apply_review(data)
    assert len(changes) == 1 and changes[0]["corrected"] == ""
    words = [w.text for ch in doc.chapters for p in ch.paragraphs for ln in p.lines for w in ln.words]
    assert "┘à╪┤┘â┘ê┘â" not in words


def test_build_review_file_writes_epub_and_changes(tmp_path):
    import numpy as np

    doc = build_document(
        ocr_pages=[[OCRWord("┘à╪┤┘â┘ê┘â", (0, 0, 1, 1), 0.3), OCRWord("╪│┘ä┘è┘à", (2, 0, 3, 1), 0.9)]],
        page_images=[np.zeros((8, 8, 3), dtype=np.uint8)],
        min_conf=0.6,
    )
    review_path = tmp_path / "review.json"
    review_path.write_text(json.dumps(export_document(doc), ensure_ascii=False, indent=2), encoding="utf-8")
    out = tmp_path / "fixed.epub"
    changes = build_review_file(review_path, out)
    assert out.exists()
    assert (tmp_path / "fixed.changes.json").exists()
    assert changes == []  # no edits applied yet -> zero changes


def test_write_changes_report(tmp_path):
    p = write_changes_report([{"original": "╪ú", "corrected": "╪¿"}], tmp_path / "out")
    data = json.loads(Path(p).read_text(encoding="utf-8"))
    assert data["count"] == 1


def test_corrected_word_no_longer_low_conf_in_rebuilt_epub(tmp_path):
    import numpy as np
    import zipfile

    doc = build_document(
        ocr_pages=[[OCRWord("┘à╪┤┘â┘ê┘â", (0, 0, 1, 1), 0.3), OCRWord("╪│┘ä┘è┘à", (2, 0, 3, 1), 0.9)]],
        page_images=[np.zeros((8, 8, 3), dtype=np.uint8)],
        min_conf=0.6,
    )
    review_path = tmp_path / "review.json"
    data = export_document(doc)
    data["chapters"][0]["paragraphs"][0]["lines"][0]["words"][0]["text_corrected"] = "┘ê╪º╪╢╪¡"
    review_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    out = tmp_path / "fixed.epub"
    build_review_file(review_path, out)

    with zipfile.ZipFile(out) as zf:
        content = "\n".join(zf.read(n).decode("utf-8") for n in zf.namelist() if n.endswith(".xhtml"))
    assert "┘ê╪º╪╢╪¡" in content  # corrected word is present
    assert content.count("low-conf") == 0  # human-corrected word is no longer low-conf


def test_write_report_contains_normalized_text(tmp_path):
    import numpy as np

    doc = build_document(
        ocr_pages=[[OCRWord("┘à╪┤┘â┘ê┘â", (0, 0, 1, 1), 0.3)]],
        page_images=[np.zeros((8, 8, 3), dtype=np.uint8)],
        min_conf=0.6,
    )
    html = write_report(doc, tmp_path / "r", None)
    assert html.exists()
    data = json.loads((tmp_path / "r.json").read_text(encoding="utf-8"))
    assert "normalized" in data["flags"][0]
    html_text = html.read_text(encoding="utf-8")
    assert "النص المنسق" in html_text  # normalized column header present
