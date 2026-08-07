"""Offline model bundling + resolution for the packaged app.

The OCR models (detector + Arabic recognizer) ship OUTSIDE the executable, in
the install data dir. This module provides:

- ``default_models_dir()``  -> portable path under the user's app-data dir.
- ``bundle_models(target)`` -> copies the trained models from the local
  PaddleX cache (~/.paddlex/official_models) into ``target``.
- ``resolve_model_dirs()``  -> (det_dir, rec_dir) to pass to PaddleOCR, or
  ``None`` to let PaddleOCR use its own defaults (dev mode).

The engine never downloads anything; if a bundled dir is missing the core
falls back to PaddleOCR defaults so development keeps working offline-ish.
"""

from __future__ import annotations

import logging
import os
import platform
import shutil
import sys
from pathlib import Path

log = logging.getLogger(__name__)

# Models actually needed for Arabic book OCR (det + rec). The server det is a
# bigger accuracy option; the mobile det is faster and sufficient.
DET_MODEL = "PP-OCRv5_mobile_det"
REC_MODEL = "arabic_PP-OCRv5_mobile_rec"

# Where installed copies live: <app-data>/epubconv/models
_APP_DATA_NAME = "epubconv"


def _sys_app_data() -> Path:
    if sys.platform.startswith("win"):
        base = os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local"
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share"
    return Path(base) / _APP_DATA_NAME


def default_models_dir() -> Path:
    """Install-data models dir; override with EPUBCONV_MODELS_DIR."""
    override = os.environ.get("EPUBCONV_MODELS_DIR")
    if override:
        return Path(override)
    return _sys_app_data() / "models"


def _paddlex_source() -> Path | None:
    """Local PaddleX cache holding the trained official models."""
    home = Path.home() / ".paddlex" / "official_models"
    if home.exists():
        return home
    if platform.system() == "Windows":
        alt = Path(os.environ.get("LOCALAPPDATA", "")) / "paddlex" / "official_models"
        if alt.exists():
            return alt
    return None


def bundle_models(target: Path | None = None) -> Path:
    """Copy det + rec models from the local PaddleX cache into ``target``
    (default: ``default_models_dir()``). Returns the target dir.

    Idempotent: existing up-to-date copies are left untouched.
    """
    target = target or default_models_dir()
    source = _paddlex_source()
    if source is None:
        raise FileNotFoundError(
            "لم يتم العثور على نماذج PaddleX محلية (C:\\Users\\<user>\\.paddlex\\official_models)."
        )
    needed = (DET_MODEL, REC_MODEL)
    missing = [name for name in needed if not (source / name).is_dir()]
    if missing:
        raise FileNotFoundError(f"نماذج مفقودة في الكاش: {missing}")

    target.mkdir(parents=True, exist_ok=True)
    for name in needed:
        dst = target / name
        if dst.is_dir() and (dst / "inference.pdiparams").exists():
            log.info("model %s already bundled, skipping", name)
            continue
        tmp = target / f".{name}.partial"
        if tmp.exists():
            shutil.rmtree(tmp, ignore_errors=True)
        log.info("bundling %s -> %s", name, dst)
        shutil.copytree(source / name, tmp)
        if tmp.exists():
            tmp.rename(dst)
    return target


def resolve_model_dirs() -> dict | None:
    """Return {'det': dir, 'rec': dir, 'det_name': str, 'rec_name': str} if a
    usable bundled copy exists, else None."""
    base = default_models_dir()
    det = base / DET_MODEL
    rec = base / REC_MODEL
    if (det / "inference.pdiparams").exists() and (rec / "inference.pdiparams").exists():
        return {
            "det_dir": str(det),
            "rec_dir": str(rec),
            "det_name": DET_MODEL,
            "rec_name": REC_MODEL,
        }
    return None


def bundle_status() -> dict:
    """For the GUI/settings screen: what's installed and where."""
    base = default_models_dir()
    return {
        "dir": str(base),
        "det_ready": (base / DET_MODEL / "inference.pdiparams").exists(),
        "rec_ready": (base / REC_MODEL / "inference.pdiparams").exists(),
    }
