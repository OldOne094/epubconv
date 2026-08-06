"""Stage 3: OCR adapter. Thin wrapper over PaddleOCR (PP-OCR), Arabic.

Produces per-word boxes + confidence. Deterministic engine; no generative step.
The engine is initialized lazily and reused (model load is expensive).
"""

from __future__ import annotations

import logging

import numpy as np

from .models import OCRWord

log = logging.getLogger(__name__)

_LANG_CODES = ("ar", "fa", "ur")  # Arabic first, then Persian/Urdu as fallbacks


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
                self._engine = PaddleOCR(
                    lang=code,
                    enable_mkldnn=False,
                    use_doc_unwarping=False,
                    use_textline_orientation=False,
                )
                return
            except Exception as exc:  # model download / lang mismatch
                last_err = exc
                log.warning("PaddleOCR init failed for lang=%s: %s", code, exc)
        raise RuntimeError(f"PaddleOCR could not initialize (tried {codes}): {last_err}")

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
            words.append(
                OCRWord(text=str(text).strip(), bbox=(float(x0), float(y0), float(x1), float(y1)), conf=float(score))
            )
        log.info("ocr: %d words on page", len(words))
        return words