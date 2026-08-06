"""Stage 2: image preprocessing for poor-quality scans (OpenCV).

Grayscale -> CLAHE contrast -> mild denoise -> deskew. Returns BGR numpy array
compatible with the OCR engine.
"""

from __future__ import annotations

import logging

import cv2
import numpy as np

log = logging.getLogger(__name__)

MAX_SIDE = 2000  # OCR long-side cap; >2000 triggers a native paddle crash on this build


def preprocess(img, debug_dir=None, page: int = 0) -> np.ndarray:
    """Normalize one PIL/RGB image for OCR. Returns BGR uint8 array."""
    arr = np.asarray(img, dtype=np.uint8)
    if arr.ndim == 3:
        gray = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
    else:
        gray = arr

    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    gray = clahe.apply(gray)

    gray = cv2.fastNlMeansDenoising(gray, h=7)

    angle = _deskew_angle(gray)
    if abs(angle) > 0.3:
        gray = _rotate(gray, angle)
        log.info("page %d deskewed by %.2f deg", page + 1, angle)

    if max(gray.shape) > MAX_SIDE:
        scale = MAX_SIDE / max(gray.shape)
        gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        log.info("page %d downscaled to %dx%d", page + 1, gray.shape[1], gray.shape[0])

    bgr = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
    if debug_dir:
        cv2.imwrite(str(debug_dir / f"page_{page + 1:03d}_preprocessed.png"), bgr)
    return bgr


def _deskew_angle(gray: np.ndarray) -> float:
    thr = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)[1]
    coords = cv2.findNonZero(thr)
    if coords is None or len(coords) < 50:
        return 0.0
    rect = cv2.minAreaRect(coords)
    angle = rect[-1]
    # minAreaRect returns the orientation of the whole page: portrait pages give
    # ~±90. Map into [-45,45] so only true skew (small angle) triggers rotation.
    if angle > 45:
        angle -= 90
    elif angle < -45:
        angle += 90
    return angle


def _rotate(gray: np.ndarray, angle: float) -> np.ndarray:
    h, w = gray.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    cos, sin = abs(m[0, 0]), abs(m[0, 1])
    nw, nh = int(h * sin + w * cos), int(h * cos + w * sin)
    m[0, 2] += nw / 2 - w / 2
    m[1, 2] += nh / 2 - h / 2
    return cv2.warpAffine(gray, m, (nw, nh), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
