"""Stage 3: OCR adapter. Thin wrapper over PaddleOCR (PP-OCR), Arabic.

Produces per-word boxes + confidence. Deterministic engine; no generative step.
The engine is initialized lazily and reused (model load is expensive).
"""

from __future__ import annotations

import logging

import numpy as np

from .models import OCRWord
from . import models_bundler

log = logging.getLogger(__name__)

_LANG_CODES = ("ar", "fa", "ur")  # Arabic first, then Persian/Urdu as fallbacks

# Boxes this much taller than wide are decorative margin strips, not text.
# Calibrated on real books: all genuine Arabic words have ratio < 1.26; the
# margin ornament in "رجال في الشمس" (5mm wide x ~34mm tall @300dpi) reads at
# 3.4-7.6. Threshold 2.5x is a safe separation.
_STRIP_ASPECT = 2.5


def _is_dependency_error(exc: Exception | None) -> bool:
    """True when the wrapped error is a PaddleX dependency check failure."""
    if exc is None:
        return False
    return "DependencyError" in type(exc).__name__ or "dependency" in str(exc).lower()


def words_to_json(words: list[OCRWord]) -> list[dict]:
    """Serialize OCR words (per-page cache format)."""
    return [{"text": w.text, "bbox": list(w.bbox), "conf": w.conf} for w in words]


def words_from_json(data: list[dict]) -> list[OCRWord]:
    return [
        OCRWord(text=item["text"], bbox=tuple(item["bbox"]), conf=float(item["conf"]))
        for item in data
    ]


def _prepare_device(use_gpu: bool) -> None:
    """Best-effort CUDA selection; CPU build stays on CPU regardless."""
    try:
        import paddle

        if use_gpu and paddle.device.is_compiled_with_cuda():
            paddle.set_device("gpu:0")
            log.info("paddle device: gpu")
        elif paddle.device.is_compiled_with_cuda():
            log.info("paddle device: gpu (auto)")
        else:
            log.info("paddle device: cpu")
    except Exception as exc:  # pragma: no cover - paddle import edge cases
        log.warning("could not configure paddle device: %s", exc)


class OcrEngine:
    def __init__(self, lang: str = "ar", use_gpu: bool = False, min_conf: float = 0.6):
        self.lang = lang
        self.use_gpu = use_gpu
        self.min_conf = min_conf
        self._engine = None

    def _load(self):
        if self._engine is not None:
            return
        from paddleocr import PaddleOCR

        _prepare_device(self.use_gpu)
        codes = _LANG_CODES if self.lang == "ar" else (self.lang,)
        last_err: Exception | None = None
        for code in codes:
            try:
                log.info("initializing PaddleOCR lang=%s", code)
                # enable_mkldnn=False: paddle 3.3 oneDNN/PIR executor is broken on
                # some CPU builds (ConvertPirAttribute2RuntimeAttribute error).
                # Aux models disabled for stability/speed: UVDoc unwarping crashes
                # native code on large pages; textline orientation is unused here.
                kwargs: dict = dict(
                    lang=code,
                    enable_mkldnn=False,
                    use_doc_unwarping=False,
                    use_textline_orientation=False,
                )
                model_dirs = models_bundler.resolve_model_dirs()
                if model_dirs is not None:
                    kwargs["text_detection_model_dir"] = model_dirs["det_dir"]
                    kwargs["text_recognition_model_dir"] = model_dirs["rec_dir"]
                    kwargs["text_detection_model_name"] = model_dirs["det_name"]
                    kwargs["text_recognition_model_name"] = model_dirs["rec_name"]
                    log.info(
                        "using bundled models: det=%s rec=%s",
                        model_dirs["det_dir"],
                        model_dirs["rec_dir"],
                    )
                self._engine = PaddleOCR(**kwargs)
                return
            except Exception as exc:  # model download / lang mismatch
                last_err = exc
                log.warning("PaddleOCR init failed for lang=%s: %s", code, exc)
        raise RuntimeError(
            f"PaddleOCR could not initialize (tried {codes}): {last_err}"
            + (
                ". When running a frozen (PyInstaller) build, this usually means a "
                "dist-info metadata file was not bundled for a dependency PaddleX checks "
                "('A dependency error occurred during pipeline creation'). Rebuild the "
                "exe so the spec bundles ALL installed dist metadata."
                if getattr(__import__("sys"), "frozen", False) and _is_dependency_error(last_err)
                else ""
            )
        )

    def run(self, img: np.ndarray) -> list[OCRWord]:
        """OCR one BGR image -> list of OCRWord (bbox in x0,y0,x1,y1)."""
        self._load()
        res = self._engine.predict(img)
        words: list[OCRWord] = []
        if not res:
            return words
        page = res[0]
        texts = page.get("rec_texts") or page.get("texts") or []
        scores = page.get("rec_scores") or page.get("scores") or []
        polys = page.get("rec_polys") or page.get("dt_polys") or page.get("boxes") or []
        for text, score, poly in zip(texts, scores, polys):
            if not text or str(text).strip() == "":
                continue
            pts = np.asarray(poly, dtype=float)
            x0, y0 = pts[:, 0].min(), pts[:, 1].min()
            x1, y1 = pts[:, 0].max(), pts[:, 1].max()
            w = float(x1 - x0)
            h = float(y1 - y0)
            # Book designs often carry a tall decorative strip in the margin
            # (typographic flourish / page ornament). PaddleOCR tries to read it
            # on every page and emits garbage (e.g. "Uq① :02L") that floods the
            # low-confidence review list. No real Arabic word is 2.5x taller than
            # wide, so drop such boxes outright instead of reviewing them.
            if w > 0 and (h / w) >= _STRIP_ASPECT:
                log.debug("dropping vertical strip word %r bbox=(%.0f,%.0f,%.0f,%.0f)", str(text), x0, y0, x1, y1)
                continue
            words.append(
                OCRWord(text=str(text).strip(), bbox=(float(x0), float(y0), float(x1), float(y1)), conf=float(score))
            )
        log.info("ocr: %d words on page", len(words))
        return words