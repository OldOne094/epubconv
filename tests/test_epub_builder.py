import zipfile

from epubconv.epub_builder import build_epub, validate_epub
from epubconv.models import OCRWord
from epubconv.structure import build_document


def w(text, x0, y0, x1, y1, conf=0.95):
    return OCRWord(text=text, bbox=(x0, y0, x1, y1), conf=conf)


def test_epub_rtl_valid_and_flagged(tmp_path):
    doc = build_document(
        ocr_pages=[
            [
                w("الفصل الأول", 300, 30, 700, 110, conf=0.99),
                w("كلمة", 850, 200, 950, 240, conf=0.99),
                w("مشكوك", 600, 200, 800, 240, conf=0.3),  # low conf
            ],
        ],
        page_images=[__import__("numpy").zeros((1400, 1000, 3), dtype="uint8")],
        min_conf=0.6,
    )
    out = tmp_path / "book.epub"
    build_epub(doc, out, min_conf=0.6)

    assert validate_epub(out) == []
    with zipfile.ZipFile(out) as zf:
        names = zf.namelist()
        htmls = [n for n in names if n.endswith(".xhtml")]
        content = "\n".join(zf.read(n).decode("utf-8") for n in htmls)
        assert 'lang="ar"' in content
        assert 'dir="rtl"' in content
        assert "الفصل الاول" in content  # normalized alef
        assert 'class="low-conf"' in content
        assert "مشكوك" in content


def test_epub_written_with_chapters(tmp_path):
    import numpy as np

    doc = build_document(
        ocr_pages=[
            [
                w("الفصل الأول", 300, 30, 700, 110, conf=0.99),
                w("نص", 900, 200, 960, 240, conf=0.99),
                w("البداية", 700, 200, 880, 240, conf=0.99),
            ],
        ],
        page_images=[np.zeros((1400, 1000, 3), dtype="uint8")],
    )
    out = tmp_path / "b.epub"
    build_epub(doc, out)
    with zipfile.ZipFile(out) as zf:
        assert any(n.endswith("content.opf") for n in zf.namelist())
        assert any(n.endswith("nav.xhtml") for n in zf.namelist())
