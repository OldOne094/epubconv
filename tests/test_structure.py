import numpy as np

from epubconv.models import OCRWord
from epubconv.structure import _line_kind, _should_skip, build_document


def w(text, x0, y0, x1, y1, conf=0.95):
    return OCRWord(text=text, bbox=(x0, y0, x1, y1), conf=conf)


def page(w, h=1400):
    return np.zeros((h, w, 3), dtype=np.uint8)


def test_heading_detection_by_size():
    body = w("نص عادي عادي", 100, 100, 900, 140)
    heading = w("الفصل الأول", 200, 30, 700, 100)  # taller
    import epubconv.arabic as ar

    ln_body = ar.build_lines([body])[0]
    ln_head = ar.build_lines([heading])[0]
    assert _line_kind(ln_head, body_h=40, page_w=1000) == "heading1"
    assert _line_kind(ln_body, body_h=40, page_w=1000) == "body"


def test_centered_short_line_is_not_heading_without_size():
    from epubconv.arabic import build_lines

    # A centered, short line whose font is body-size must NOT be a heading
    # (dialogue/emphasis lines in novels are centered too).
    centered = build_lines([w("العنوان", 400, 50, 600, 100)])[0]  # height 50, body_h 45
    assert _line_kind(centered, body_h=45, page_w=1000) == "body"


def test_document_assembles_chapters_and_flagged():
    doc = build_document(
        ocr_pages=[
            [
                w("الفصل الأول", 300, 30, 700, 110, conf=0.99),  # height 80 (heading)
                w("جملة", 900, 200, 980, 240, conf=0.99),  # height 40 (body)
                w("واضحة", 700, 300, 800, 340),
                w("ثانية", 600, 400, 700, 440),
                w("ثالثة", 500, 500, 600, 540),
                w("رابعة", 400, 600, 500, 640),
                w("خامسة", 300, 700, 400, 740),
                w("سادسة", 200, 800, 300, 840),
            ],
        ],
        page_images=[page(1000)],
        min_conf=0.6,
    )
    assert len(doc.chapters) == 1
    assert doc.chapters[0].title == "الفصل الاول"  # normalized alef
    assert doc.chapters[0].paragraphs, "expected body paragraphs after the heading"
    assert all(not p.kind.startswith("heading") for p in doc.chapters[0].paragraphs)
    assert doc.title == "الفصل الاول"


def test_low_conf_word_is_flagged():
    doc = build_document(
        ocr_pages=[
            [
                w("سليم", 800, 100, 950, 140, conf=0.9),
                w("غامض", 500, 100, 700, 140, conf=0.3),
            ],
        ],
        page_images=[page(1000)],
        min_conf=0.6,
    )
    assert len(doc.flagged) == 1
    assert doc.flagged[0].text == "غامض"
    assert doc.flagged[0].page == 1


def test_page_numbers_are_skipped_in_all_scripts():
    for bad in (
        "V.",
        "V٨",
        "O.",
        "a",
        "٠",
        "٢٦",
        "٧٦",
        "50",
        "_",
        "W",
    ):
        assert _should_skip(bad), f"{bad!r} should be skipped"
    for good in (
        "نص عربي حقيقي",
        "الفصل الأول",
        "ليال",
        "CAحا",
    ):
        assert not _should_skip(good), f"{good!r} should be kept"


def test_contextual_heading_first_line_centered_big_gap():
    from epubconv.arabic import build_lines

    # Section title: first line of page, short, centered, big empty gap below.
    title = build_lines([w("مروان", 550, 100, 670, 200)])[0]  # h=100, cx=610 (centered)
    assert _line_kind(title, body_h=74, page_w=1220, gap=350, is_first=True) == "heading1"
    # same title but NOT first line -> falls back to size ratio only (no heading)
    assert _line_kind(title, body_h=74, page_w=1220, gap=350, is_first=False) == "body"


def test_dialogue_first_line_is_not_heading():
    from epubconv.arabic import build_lines

    # Dialogue starting a page: sits flush right, followed immediately by text.
    dialogue = build_lines([w("اعيدها لك؟", 950, 100, 1090, 165)])[0]
    assert _line_kind(dialogue, body_h=74, page_w=1220, gap=15, is_first=True) == "body"


def test_centered_heading_without_gap_is_not_heading():
    from epubconv.arabic import build_lines

    # A centered short line but no empty gap below it (mid-paragraph emphasis).
    line = build_lines([w("نص قصير", 550, 100, 670, 165)])[0]
    assert _line_kind(line, body_h=74, page_w=1220, gap=20, is_first=True) == "body"


def test_numbered_heading_detected_by_pattern_at_body_size():
    from epubconv.arabic import build_lines

    # A section title set at BODY size: size-ratio would say body, the pattern
    # channel correctly calls it a heading.
    for title in ("الفصل الأول", "الفصل ٣", "الباب الخامس", "القسم الثاني"):
        ln = build_lines([w(title, 300, 100, 700, 140)])[0]  # height 40 == body 40
        assert _line_kind(ln, body_h=40, page_w=1000) == "heading1", title
    # A longer reading line starting with a chapter word is NOT a heading.
    ln = build_lines([w("الفصل الأول من الكتاب الممتع", 300, 100, 700, 140)])[0]
    assert _line_kind(ln, body_h=40, page_w=1000) == "body"


def test_running_header_removed_across_pages():
    header = "رواية رجال في الشمس"
    doc = build_document(
        ocr_pages=[
            [w(header, 400, 30, 800, 70, conf=0.99), w("نص", 900, 500, 980, 540, conf=0.99)],
            [w(header, 400, 30, 800, 70, conf=0.99), w("ثاني", 900, 500, 980, 540, conf=0.99)],
            [w(header, 400, 30, 800, 70, conf=0.99), w("ثالث", 900, 500, 980, 540, conf=0.99)],
        ],
        page_images=[page(1200, h=1400)] * 3,
        min_conf=0.6,
    )
    texts = " ".join(ch.title + " " + " ".join(p.text for p in ch.paragraphs) for ch in doc.chapters)
    assert header not in texts


def test_adaptive_paragraph_break_on_large_gap():
    # Body lines with a small consistent gap merge into one paragraph; a much
    # larger gap (a real hard break) separates paragraphs.
    doc = build_document(
        ocr_pages=[
            [
                w("جملة", 900, 100, 980, 140, conf=0.99),
                w("اولى", 800, 160, 880, 200, conf=0.99),   # gap 20
                w("ثانية", 800, 220, 880, 260, conf=0.99),  # gap 20
                w("فاصلة", 900, 400, 980, 440, conf=0.99),  # gap 140 (break)
                w("اخيرة", 900, 460, 980, 500, conf=0.99),
            ],
        ],
        page_images=[page(1200, h=1400)],
        min_conf=0.6,
    )
    assert len(doc.chapters) == 1
    body_paras = [p for p in doc.chapters[0].paragraphs if not p.kind.startswith("heading")]
    assert len(body_paras) == 2


def _body_paras(doc):
    return [p for p in doc.chapters[0].paragraphs if not p.kind.startswith("heading")]


def test_paragraph_continuing_across_page_is_merged():
    # Page 0 ends mid-paragraph (no terminal punctuation); page 1 continues it.
    # EPUB that is reflowable must NOT split this into two spaced paragraphs.
    doc = build_document(
        ocr_pages=[
            [
                w("كان", 900, 100, 980, 140, conf=0.99),
                w("نص", 800, 160, 880, 200, conf=0.99),      # page 0, one paragraph
            ],
            [
                w("مستمرا", 900, 100, 980, 140, conf=0.99),  # page 1 continues
                w("الي", 800, 160, 880, 200, conf=0.99),
            ],
        ],
        page_images=[page(1200, h=1400)] * 2,
        min_conf=0.6,
    )
    paras = _body_paras(doc)
    # merged into a single paragraph spanning both pages, no artificial split
    assert len(paras) == 1
    assert paras[0].text == "كان نص مستمرا الي"


def test_paragraph_finished_at_page_end_stays_merged_apart():
    # Page 0 ends a complete paragraph with a period -> it must NOT flow into
    # page 1, so they remain two distinct paragraphs.
    doc = build_document(
        ocr_pages=[
            [
                w("انتهى", 900, 100, 980, 140, conf=0.99),
                w("الكلام.", 800, 160, 880, 200, conf=0.99),  # para ends with '.'
            ],
            [
                w("فصل", 900, 100, 980, 140, conf=0.99),     # new paragraph next page
                w("جديد", 800, 160, 880, 200, conf=0.99),
            ],
        ],
        page_images=[page(1200, h=1400)] * 2,
        min_conf=0.6,
    )
    paras = _body_paras(doc)
    assert len(paras) == 2  # finished paragraph + new paragraph stay separate
