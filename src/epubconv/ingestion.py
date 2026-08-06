"""Stage 1: input -> list of page images (PIL, RGB)."""

from __future__ import annotations

import logging
from pathlib import Path

from PIL import Image

log = logging.getLogger(__name__)

SUPPORTED_IMAGE = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp"}

# Photo-page (cover) detection thresholds, calibrated on real scans:
# a photographic cover is dark + saturated; a text page is near-white + grey.
_PHOTO_NEAR_WHITE_MAX = 0.6
_PHOTO_SATURATION_MIN = 5.0


def is_photo_page(img: Image.Image) -> bool:
    """True when a page looks photographic (cover) rather than printed text.

    Works on both text-layer PDFs and pure scans (no reliance on a text layer,
    which may be entirely absent in scanned books). Uses downsampling so the
    check stays cheap relative to the rasterization cost.
    """
    import numpy as np

    small = img.resize((max(1, img.width // 4), max(1, img.height // 4)))
    arr = np.asarray(small, dtype=int)
    near_white = float((arr.mean(axis=2) > 230).mean())
    saturation = float((arr.max(axis=2) - arr.min(axis=2)).mean())
    return near_white < _PHOTO_NEAR_WHITE_MAX and saturation > _PHOTO_SATURATION_MIN


def ingest(path: Path, dpi: int = 300) -> tuple[list[Image.Image], set[int]]:
    """Return (RGB PIL images per page, 0-based indices of photo/cover pages).

    PDFs are rasterized at `dpi`; cover-like pages are detected and returned
    separately so the pipeline can skip OCR on them (they carry no reading text).
    """
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"input not found: {path}")

    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return _rasterize_pdf(path, dpi)
    if suffix in SUPPORTED_IMAGE:
        img = Image.open(path).convert("RGB")
        log.info("ingested image %s (%sx%s)", path.name, img.width, img.height)
        return [img], set()
    raise ValueError(f"unsupported input type: {suffix} (supported: PDF, {sorted(SUPPORTED_IMAGE)})")


def _rasterize_pdf(path: Path, dpi: int) -> tuple[list[Image.Image], set[int]]:
    import fitz  # pymupdf

    pages: list[Image.Image] = []
    photo_pages: set[int] = set()
    with fitz.open(path) as doc:
        zoom = dpi / 72.0
        mat = fitz.Matrix(zoom, zoom)
        for i, page in enumerate(doc):
            pix = page.get_pixmap(matrix=mat, alpha=False)
            img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            pages.append(img)
            if is_photo_page(img):
                photo_pages.add(i)
                log.info("page %d classified as photo page (OCR skipped)", i + 1)
            log.info("rasterized pdf page %d (%sx%s)", i + 1, pix.width, pix.height)
    log.info("ingested pdf %s -> %d pages @%ddpi (%d photo pages)", path.name, len(pages), dpi, len(photo_pages))
    return pages, photo_pages
