"""Build a tiny multi-page Arabic book (PNG pages + a PDF) as a demo input."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tests"))
from fixtures import render_page

import fitz

OUT = Path(__file__).resolve().parent / "out_demo"
OUT.mkdir(parents=True, exist_ok=True)

pages = [
    [
        "الكتاب الأول",
        "",
        "الفصل الأول: البداية",
        "",
        "كانت الأرض خربة وفارغة وعلى وجه الغمر ظلام",
        "ثم قال الله ليكن نور فكان نور",
        "ورأى الله النور أنه حسن وفصل بينهما",
    ],
    [
        "الفصل الثاني",
        "",
        "ورأى الله النور أنه حسن وفصل بين النور والظلام",
        "ودعا الله النور نهارا والظلام ليلا",
        "وكان مساء وكان صباح اليوم الأول",
    ],
]
pngs = []
for i, lines in enumerate(pages):
    p = OUT / f"page_{i + 1}.png"
    render_page(lines, font_size=44).save(p)
    pngs.append(p)

pdf = OUT / "book_sample.pdf"
doc = fitz.open()
for p in pngs:
    pg = doc.new_page(width=1100, height=1400)
    pg.insert_image(fitz.Rect(0, 0, 1100, 1400), filename=str(p))
doc.save(str(pdf))
print("PDF:", pdf)
print("PNGs:", [str(p) for p in pngs])