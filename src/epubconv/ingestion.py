"""Stage 1: input -> list of page images (PIL, RGB)."""

from __future__ import annotations

import logging
from pathlib import Path

from PIL import Image

log = logging.getLogger(__name__)

SUPPORTED_IMAGE = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp"}


def ingest(path: Path, dpi: int = 300) -> list[Image.Image]:
    """Return one RGB PIL image per page. PDFs are rasterized at `dpi`."""
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"input not found: {path}")

    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return _rasterize_pdf(path, dpi)
    if suffix in SUPPORTED_IMAGE:
        img = Image.open(path).convert("RGB")
        log.info("ingested image %s (%sx%s)", path.name, img.width, img.height)
        return [img]
    raise ValueError(f"unsupported input type: {suffix} (supported: PDF, {sorted(SUPPORTED_IMAGE)})")


def _rasterize_pdf(path: Path, dpi: int) -> list[Image.Image]:
    import fitz  # pymupdf

    pages: list[Image.Image] = []
    with fitz.open(path) as doc:
        zoom = dpi / 72.0
        mat = fitz.Matrix(zoom, zoom)
        for i, page in enumerate(doc):
            pix = page.get_pixmap(matrix=mat, alpha=False)
            img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            pages.append(img)
            log.info("rasterized pdf page %d (%sx%s)", i + 1, pix.width, pix.height)
    log.info("ingested pdf %s -> %d pages @%ddpi", path.name, len(pages), dpi)
    return pages
