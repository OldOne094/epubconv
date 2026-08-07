"""Stage 7/8: EPUB3 (RTL Arabic) assembly + structural validation.

Deterministic serialization: paragraphs -> <p>, headings -> <h1>/<h2>,
low-confidence words -> <span class="low-conf"> (never dropped or invented).
"""

from __future__ import annotations

import html
import logging
import zipfile
from pathlib import Path

from .arabic import normalize_word
from .models import Document

log = logging.getLogger(__name__)

CSS = """\
body {
  direction: rtl;
  text-align: justify;
  line-height: 1.8;
  margin: 5%;
  font-family: "Amiri", "Noto Naskh Arabic", "Traditional Arabic", "Segoe UI", "Arial", serif;
}
p { text-indent: 1.2em; margin: 0 0 0.8em 0; }
h1 { font-size: 1.6em; text-align: center; margin: 1.4em 0; }
h2 { font-size: 1.25em; text-align: center; margin: 1.2em 0 0.6em; }
.cover-title { text-align: center; font-size: 2em; margin-top: 40%; }
.low-conf { text-decoration: underline dotted; background: #fff3cd; }
"""


def _xhtml(title: str, body: str) -> str:
    t = html.escape(title)
    return (
        "<!DOCTYPE html>\n"
        f'<html xmlns="http://www.w3.org/1999/xhtml" lang="ar" dir="rtl">\n'
        f"<head>\n<title>{t}</title>\n<link rel=\"stylesheet\" href=\"style.css\"/>\n</head>\n"
        f"<body>\n{body}\n</body>\n</html>"
    )


def _cover_file_path(output: Path) -> Path:
    """Sidecar cover JPEG next to the EPUB, so a later `review build` (which has
    no PIL page images) can re-embed the same cover instead of dropping it."""
    return output.parent / (output.stem + "_cover.jpg")


def _para_html(para, min_conf: float, strip_diacritics: bool, split_glued: bool = False) -> str:
    tag = "p"
    if para.kind == "heading1":
        tag = "h1"
    elif para.kind == "heading2":
        tag = "h2"
    tokens: list[str] = []
    for line in para.lines:
        for w in line.words:
            t = normalize_word(w.text, strip_diacritics, split_glued)
            if not t:
                continue
            if w.conf < min_conf:
                tokens.append(f'<span class="low-conf">{html.escape(t)}</span>')
            else:
                tokens.append(html.escape(t))
    text = " ".join(tokens)
    return f"<{tag}>{text}</{tag}>\n"


def build_epub(
    doc: Document,
    output: Path,
    min_conf: float = 0.6,
    strip_diacritics: bool = True,
    cover_image=None,
    split_glued: bool = False,
) -> Path:
    """Write a validated EPUB3 to `output`; returns `output`."""
    import ebooklib
    from ebooklib import epub

    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)

    book = epub.EpubBook()
    book.set_identifier(hash_id := _identifier(doc.title))
    book.set_title(doc.title or "epubconv")
    book.set_language("ar")
    if doc.author:
        book.add_metadata("DC", "creator", doc.author)
    book.add_metadata("OPF", "generator", "epubconv", {"name": "generator", "content": "epubconv"})

    css = epub.EpubItem(uid="style", file_name="style.css", media_type="text/css", content=CSS)
    book.add_item(css)

    toc: list = []
    spine = ["nav"]
    items: list = []

    cover_page = epub.EpubHtml(title=doc.title or "epubconv", file_name="title.xhtml", lang="ar", direction="rtl")
    cover_page.content = _xhtml(
        doc.title or "epubconv",
        f'<div class="cover-title">{html.escape(doc.title or "epubconv")}</div>',
    )
    cover_page.add_item(css)
    book.add_item(cover_page)
    spine.insert(1, cover_page)

    cover_sidecar = _cover_file_path(output)
    if cover_image is not None:
        import io

        buf = io.BytesIO()
        rgb = cover_image.convert("RGB")
        rgb.save(buf, format="JPEG", quality=88)
        buf.seek(0)
        book.set_cover("cover.jpg", buf.getvalue())
        cover_sidecar.write_bytes(buf.getvalue())  # persist for later `review build`
    elif cover_sidecar.exists():
        book.set_cover("cover.jpg", cover_sidecar.read_bytes())  # re-embed after review rebuild

    for i, ch in enumerate(doc.chapters):
        body = []
        if ch.title:
            body.append(f"<h1>{html.escape(ch.title)}</h1>")
        for para in ch.paragraphs:
            if para.text:
                body.append(_para_html(para, min_conf, strip_diacritics, split_glued))
        fname = f"ch{i:03d}.xhtml"
        item = epub.EpubHtml(title=ch.title or f"ch{i}", file_name=fname, lang="ar", direction="rtl")
        item.content = _xhtml(ch.title or "", "".join(body))
        item.add_item(css)
        book.add_item(item)
        items.append(item)
        toc.append(item)

    book.toc = tuple(toc)
    book.spine = spine + items
    book.add_item(epub.EpubNcx())
    book.add_item(epub.EpubNav())

    log.info("writing epub with %d chapters -> %s", len(doc.chapters), output)
    epub.write_epub(str(output), book)

    errors = validate_epub(output)
    if errors:
        raise RuntimeError("epub validation failed: " + "; ".join(errors))
    log.info("epub written and validated: %s", output)
    return output


def _identifier(title: str) -> str:
    import hashlib
    import time

    return hashlib.sha1(f"{title}|{time.time()}".encode("utf-8")).hexdigest()


def validate_epub(path: Path) -> list[str]:
    """Structural validation of the produced EPUB container."""
    errors: list[str] = []
    try:
        with zipfile.ZipFile(path) as zf:
            names = zf.namelist()
            required = ("mimetype", "META-INF/container.xml")
            for req in required:
                if req not in names:
                    errors.append(f"missing {req}")
            if "mimetype" in names:
                if zf.read("mimetype").decode("utf-8").strip() != "application/epub+zip":
                    errors.append("bad mimetype")
            if not any(n.endswith("content.opf") for n in names):
                errors.append("missing content.opf")
            if not any(n.endswith("nav.xhtml") for n in names):
                errors.append("missing nav.xhtml")
            htmls = [n for n in names if n.endswith(".xhtml")]
            rtl = any(b'lang="ar"' in zf.read(n) and b'dir="rtl"' in zf.read(n) for n in htmls)
            if not rtl:
                errors.append("no rtl/ar content document found")
    except zipfile.BadZipFile:
        errors.append("not a zip")
    except FileNotFoundError:
        errors.append("file not found")
    return errors
