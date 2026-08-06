"""Test fixtures: render real Arabic text to images (shaped RTL) for E2E tests.

Uses arabic_reshaper + python-bidi so a naive PIL renderer draws correctly
joined Arabic. Test-only dependency, never imported by the package itself.
"""

from __future__ import annotations

from PIL import Image, ImageDraw, ImageFont

FONT = r"C:\Windows\Fonts\arabtype.ttf"


def render_page(
    lines: list[str],
    font_size: int = 30,
    width: int = 1200,
    height: int = 1600,
    margin: int = 60,
    line_gap: int = 6,
) -> Image.Image:
    """Render lines of Arabic text as a white page image (RGB)."""
    import arabic_reshaper
    from bidi.algorithm import get_display

    img = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(img)
    font = ImageFont.truetype(FONT, font_size)
    y = margin
    for ln in lines:
        shaped = get_display(arabic_reshaper.reshape(ln))
        draw.text((margin, y), shaped, font=font, fill="black")
        y += font_size + line_gap
    return img


def sample_book() -> list[str]:
    """A short Arabic text resembling a book excerpt (ground truth)."""
    return [
        "الفصل الأول",
        "في البداية خلق الله السماوات والأرض",
        "وكانت الأرض خربة وفارغة وعلى وجه الغمر ظلام",
        "ثم قال الله ليكن نور فكان نور",
        "الفصل الثاني",
        "ورأى الله النور أنه حسن",
        "وفصل الله بين النور والظلام",
    ]
