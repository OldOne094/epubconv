from epubconv.arabic import build_lines, is_arabic, normalize_word
from epubconv.models import OCRWord


def w(text, x0, y0, x1, y1, conf=0.95):
    return OCRWord(text=text, bbox=(x0, y0, x1, y1), conf=conf)


def test_is_arabic():
    assert is_arabic("مرحبا بك")
    assert not is_arabic("hello world")
    assert not is_arabic("123")
    assert is_arabic("رقم 123")  # majority arabic


def test_normalize_word_variants():
    assert normalize_word("أحمد", True) == "احمد"
    assert normalize_word("بئر", True) == "بئر"  # hamza seat kept verbatim
    assert normalize_word("ىي", True) == "يي"  # alef maqsura -> yeh
    assert normalize_word("كَلِمَةْ", True) == "كلمة"  # diacritics stripped
    assert normalize_word("كـ", True) == "ك"  # tatweel stripped
    assert normalize_word("ذو\u200f", True) == "ذو"  # zero-width removed


def test_build_lines_rtl_order_and_spaces():
    # Logical "مرحبا بك": مرحبا is FIRST, so it sits rightmost (higher x).
    words = [
        w("مرحبا", 700, 10, 900, 60),
        w("بك", 400, 10, 600, 60),
    ]
    lines = build_lines(words)
    assert len(lines) == 1
    assert lines[0].text == "مرحبا بك"  # space restored -> merged-words bug fixed


def test_build_lines_keeps_glued_token_verbatim():
    # Engine merged two words into one token: we never guess splits.
    words = [w("مرحبابك", 400, 10, 900, 60)]
    lines = build_lines(words)
    assert lines[0].text == "مرحبابك"


def test_build_lines_two_rows_top_to_bottom():
    # Logical line 1 "السطر الاول": السطر first -> rightmost.
    words = [
        w("السطر", 800, 100, 950, 140),
        w("الاول", 600, 100, 780, 140),
        w("الثاني", 700, 200, 900, 240),
    ]
    lines = build_lines(words)
    assert len(lines) == 2
    assert lines[0].text == "السطر الاول"
    assert lines[1].text == "الثاني"
    assert lines[0].bbox[1] < lines[1].bbox[1]


def test_build_lines_min_conf_tracks_lowest_word():
    words = [
        w("كلمة", 700, 10, 900, 60, conf=0.99),
        w("رديئة", 400, 10, 620, 60, conf=0.4),
    ]
    lines = build_lines(words)
    assert lines[0].min_conf == 0.4


def test_ltr_line_keeps_ltr_order():
    words = [w("Hello", 100, 10, 250, 50), w("World", 300, 10, 450, 50)]
    lines = build_lines(words)
    assert lines[0].text == "Hello World"


def test_split_glued_arabic_particle():
    from epubconv.arabic import split_glued_arabic

    # Only the unambiguous clitic + definite-article pattern is split.
    assert split_glued_arabic("باليوم") == "ب اليوم"
    assert split_glued_arabic("بالعكس") == "ب العكس"
    assert split_glued_arabic("والسلام") == "و السلام"
    assert split_glued_arabic("فالباب") == "ف الباب"


def test_split_glued_arabic_no_particle_left_verbatim():
    from epubconv.arabic import split_glued_arabic

    # two ordinary words with no safe particle -> kept verbatim
    assert split_glued_arabic("مرحبابك") == "مرحبابك"
    # a REAL standalone word must never be split into a false clitic
    assert split_glued_arabic("كلمة") == "كلمة"
    assert split_glued_arabic("وقال") == "وقال"
    # too short
    assert split_glued_arabic("اب") == "اب"


def test_build_lines_split_glued_opt_in():
    lines = build_lines([w("باليوم", 400, 10, 900, 60)], split_glued=True)
    assert lines[0].text == "ب اليوم"
    # default keeps glued tokens verbatim (no-hallucination contract)
    lines_default = build_lines([w("باليوم", 400, 10, 900, 60)])
    assert lines_default[0].text == "باليوم"


def test_build_lines_two_columns_rtl():
    # Two Arabic columns: right column read first, then left. Right column has
    # two rows (يمين then الاول); left column one row (يسار). Without column
    # detection these would interleave by y.
    words = [
        w("الاول", 900, 200, 1100, 240),  # right column, 2nd row
        w("يمين", 900, 100, 1100, 140),   # right column, 1st row
        w("يسار", 100, 100, 300, 140),    # left column
    ]
    lines = build_lines(words)
    assert [ln.text for ln in lines] == ["يمين", "الاول", "يسار"]


def test_build_lines_small_word_between_rows_not_merged():
    # A short word halfway between two rows must not be swallowed by either;
    # overlap-ratio clustering keeps it on its closest row.
    words = [
        w("سطر", 800, 100, 950, 140),
        w("اول", 600, 100, 780, 140),
        w("لكن", 700, 185, 800, 195),  # tiny, centered between rows 1 and 2
        w("ثاني", 700, 240, 900, 280),
    ]
    lines = build_lines(words)
    assert [ln.text for ln in lines] == ["سطر اول", "لكن", "ثاني"]
