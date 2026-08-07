"""Stage orchestration: ingest -> preprocess -> ocr -> reconstruct -> structure -> epub -> report."""

from __future__ import annotations

import json
import logging
import multiprocessing as mp
import os
import shutil
import tempfile
import time
from dataclasses import dataclass
from html import escape as h
from pathlib import Path
from typing import Callable

import numpy as np

from . import __version__
from .epub_builder import build_epub
from .ingestion import ingest
from .ocr import OcrEngine, words_from_json, words_to_json
from .preprocess import preprocess
from .review import export_document
from .structure import build_document

log = logging.getLogger(__name__)

_worker_engine: OcrEngine | None = None  # per-process engine cache (workers only)


def _configure_worker_threads(threads: int = 2) -> None:
    """Limit BLAS/paddle threads per worker so N workers do not oversubscribe
    the CPU (N x 8 threads on 8 cores caused native hangs on this machine)."""
    import os

    for var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
        os.environ.setdefault(var, str(threads))
    try:
        import paddle

        paddle.set_num_threads(threads)
    except Exception:  # pragma: no cover - paddle edge cases
        pass


_PAGE_TIMEOUT = 900  # seconds; server_det@300dpi on CPU can exceed 420s/page


def _ocr_worker(args: tuple) -> tuple[int, list]:
    """Process-local OCR worker. Runs in a spawned child; the engine is created
    once per process (model load is expensive) and reused. The temp .npy is
    NOT deleted here: cleanup happens in the parent after the result is safely
    collected, so a timeout-triggered pool rebuild never loses the file a
    re-queued page still needs (np.load would otherwise fail with ENOENT)."""
    global _worker_engine
    _configure_worker_threads()
    idx, img_path, lang, use_gpu, min_conf = args
    if _worker_engine is None:
        _worker_engine = OcrEngine(lang=lang, use_gpu=use_gpu, min_conf=min_conf)
    arr = np.load(img_path)
    return idx, _worker_engine.run(arr)


def _ocr_parallel(
    processed: list[np.ndarray],
    todo: list[int],
    lang: str,
    use_gpu: bool,
    min_conf: float,
    workers: int,
    cache_dir: Path | None,
    results: dict[int, list],
    tmp: Path,
    on_page: Callable[[int, int], None] | None = None,
    total: int = 0,
) -> list[int]:
    """OCR `todo` pages with a pool, enforcing a per-page deadline. A page that
    exceeds the deadline is skipped (recorded in the returned list) instead of
    hanging the whole book. The pool is NEVER terminated on timeout: killing a
    worker stuck inside native PaddleOCR code deadlocks pool.join() on Windows
    spawn, so we simply abandon that page's AsyncResult and let the free worker
    keep processing the queue (the stuck worker drains on its own in time)."""
    from collections import deque

    ctx = mp.get_context("spawn")
    pool = ctx.Pool(workers)
    queue = deque(todo)
    pending: dict[int, tuple[float, object]] = {}  # page -> (deadline, AsyncResult)
    attempts: dict[int, int] = {}
    failed: list[int] = []
    if on_page is None:
        on_page = lambda _done, _total: None
    done_count = 0
    try:
        while queue or pending:
            while queue and len(pending) < workers:
                i = queue.popleft()
                img_path = Path(tmp) / f"p{i}.npy"
                np.save(img_path, processed[i])
                ar = pool.apply_async(_ocr_worker, ((i, str(img_path), lang, use_gpu, min_conf),))
                pending[i] = (time.monotonic() + _PAGE_TIMEOUT, ar)

            now = time.monotonic()
            expired = [i for i, (dl, _ar) in pending.items() if now >= dl]
            if expired:
                for i in expired:
                    attempts[i] = attempts.get(i, 0) + 1
                    log.warning("page %d OCR exceeded %ds (attempt %d); page skipped",
                                i + 1, _PAGE_TIMEOUT, attempts[i])
                    failed.append(i)
                    pending.pop(i, None)
                continue

            finished = [i for i, (_dl, ar) in pending.items() if ar.ready()]
            for i in finished:
                _dl, ar = pending.pop(i)
                try:
                    idx, words = ar.get()
                    results[idx] = words
                    if cache_dir:
                        (cache_dir / f"ocr_page_{idx:05d}.json").write_text(
                            json.dumps(words_to_json(words), ensure_ascii=False), encoding="utf-8"
                        )
                    log.info("page %d/%d done", idx + 1, len(processed))
                except Exception as exc:  # worker crashed without a result
                    log.error("page %d OCR failed: %s; page skipped", i + 1, exc)
                    failed.append(i)
                finally:
                    try:
                        os.remove(Path(tmp) / f"p{i}.npy")
                    except OSError:
                        pass
                    done_count += 1
                    on_page(min(done_count, total), total)
            if not finished and not expired:
                time.sleep(0.2)
    finally:
        pool.terminate()
        pool.join()
    return failed


def _ocr_all(
    processed: list[np.ndarray],
    lang: str,
    use_gpu: bool,
    min_conf: float,
    workers: int,
    cache_dir: Path | None,
    photo_pages: set[int] | None = None,
    exclude_pages: set[int] | None = None,
    on_page: Callable[[int, int], None] | None = None,
) -> list[list]:
    """OCR all preprocessed pages, optionally in parallel and cached on disk.
    Cached pages are loaded and skipped (resume support); image arrays are handed
    to workers through short-lived temp .npy files to avoid huge pickles and to
    keep disk usage bounded. Photo/cover pages are never OCR'd (no reading text).
    ``on_page(done, total)`` is invoked as each page finishes so callers (GUI)
    can show real progress instead of a stuck bar."""
    photo_pages = photo_pages or set()
    exclude_pages = exclude_pages or set()
    n = len(processed)
    if on_page is None:
        on_page = lambda _done, _total: None
    results: dict[int, list] = {}
    if cache_dir:
        cache_dir.mkdir(parents=True, exist_ok=True)
        for f in sorted(cache_dir.glob("ocr_page_*.json")):
            try:
                idx = int(f.stem.rsplit("_", 1)[1])
                results[idx] = words_from_json(json.loads(f.read_text(encoding="utf-8")))
            except (ValueError, KeyError, json.JSONDecodeError):
                log.warning("ignoring corrupt cache file %s", f)
        if results:
            log.info("ocr cache: %d/%d pages loaded", len(results), n)

    for i in photo_pages | exclude_pages:
        results.pop(i, None)  # photo/excluded page cached/processed before -> drop it
    todo = [i for i in range(n) if i not in results and i not in photo_pages and i not in exclude_pages]
    failed: list[int] = []
    if not todo:
        log.info("ocr: all pages served from cache")
        for done in range(n):
            on_page(done + 1, n)
    elif workers > 1:
        tmp = Path(tempfile.mkdtemp(prefix="epubconv_ocr_"))
        try:
            failed = _ocr_parallel(processed, todo, lang, use_gpu, min_conf, workers, cache_dir, results, tmp, on_page, n)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    else:
        engine = OcrEngine(lang=lang, use_gpu=use_gpu, min_conf=min_conf)
        for i in todo:
            results[i] = engine.run(processed[i])
            if cache_dir:
                (cache_dir / f"ocr_page_{i:05d}.json").write_text(
                    json.dumps(words_to_json(results[i]), ensure_ascii=False), encoding="utf-8"
                )
            log.info("page %d/%d done", i + 1, n)
            on_page(i + 1, n)
    if failed:
        log.warning("pages skipped after OCR timeouts: %s", [f + 1 for f in failed])

    return [results.get(i, []) for i in range(n)]


@dataclass
class ConvertResult:
    epub_path: Path
    report_path: Path
    pages: int
    chapters: int
    flagged: int
    duration_s: float


def convert(
    input_path: str | Path,
    output_path: str | Path,
    dpi: int = 300,
    min_conf: float = 0.6,
    use_gpu: bool = False,
    lang: str = "ar",
    debug_dir: str | Path | None = None,
    strip_diacritics: bool = True,
    workers: int = 1,
    cache_dir: str | Path | None = None,
    doc_json: str | Path | None = None,
    exclude_pages: set[int] | None = None,
    title: str | None = None,
    author: str | None = None,
    split_glued: bool = False,
    on_page: Callable[[int, int], None] | None = None,
) -> ConvertResult:
    import time

    started = time.monotonic()
    input_path = Path(input_path)
    output_path = Path(output_path)
    if output_path.suffix.lower() != ".epub":
        raise ValueError(f"output must be a .epub file: {output_path}")

    debug = Path(debug_dir) if debug_dir else None
    if debug:
        debug.mkdir(parents=True, exist_ok=True)
        shutil.rmtree(debug, ignore_errors=True)
        debug.mkdir(parents=True, exist_ok=True)

    log.info("epubconv %s: %s -> %s (dpi=%d min_conf=%.2f gpu=%s)", __version__, input_path, output_path, dpi, min_conf, use_gpu)
    pages_pil, photo_pages = ingest(input_path, dpi)
    if not pages_pil:
        raise RuntimeError("no pages extracted from input")

    exclude_pages = exclude_pages or set()
    photo_pages = photo_pages | exclude_pages
    if exclude_pages:
        log.info("excluding %d page(s) from OCR: %s", len(exclude_pages), sorted(p + 1 for p in exclude_pages))

    processed: list = []
    for i, img in enumerate(pages_pil):
        processed.append(preprocess(img, debug, page=i))

    ocr_pages = _ocr_all(
        processed,
        lang=lang,
        use_gpu=use_gpu,
        min_conf=min_conf,
        workers=workers,
        cache_dir=Path(cache_dir) if cache_dir else None,
        photo_pages=photo_pages,
        exclude_pages=exclude_pages,
        on_page=on_page,
    )

    doc = build_document(
        ocr_pages,
        processed,
        min_conf=min_conf,
        debug_dir=debug,
        strip_diacritics=strip_diacritics,
        split_glued=split_glued,
        book_title=title,
        author=author,
    )

    if doc_json:
        dpath = Path(doc_json)
        dpath.parent.mkdir(parents=True, exist_ok=True)
        dpath.write_text(json.dumps(export_document(doc), ensure_ascii=False, indent=2), encoding="utf-8")
        log.info("document exported for review: %s", dpath)

    cover_image = None
    if photo_pages:
        first_photo = min(photo_pages)
        cover_image = pages_pil[first_photo]
        log.info("using page %d as book cover", first_photo + 1)

    epub_path = build_epub(
        doc,
        output_path,
        min_conf=min_conf,
        strip_diacritics=strip_diacritics,
        cover_image=cover_image,
        split_glued=split_glued,
    )
    report_path = write_report(doc, output_path.parent / (output_path.stem + "_review"), debug, strip_diacritics, photo_pages)

    elapsed = time.monotonic() - started
    log.info(
        "done: %d pages -> %d chapters, %d flagged words, %.1fs",
        len(pages_pil),
        len(doc.chapters),
        len(doc.flagged),
        elapsed,
    )
    return ConvertResult(
        epub_path=epub_path,
        report_path=report_path,
        pages=len(pages_pil),
        chapters=len(doc.chapters),
        flagged=len(doc.flagged),
        duration_s=elapsed,
    )


def write_report(
    doc,
    report_base: Path,
    debug_dir: Path | None,
    strip_diacritics: bool = True,
    photo_pages: set[int] | None = None,
) -> Path:
    """Persist the review report as HTML + JSON."""
    from .arabic import normalize_word

    photo_pages = photo_pages or set()
    report_base.parent.mkdir(parents=True, exist_ok=True)
    json_path = Path(str(report_base) + ".json")
    html_path = Path(str(report_base) + ".html")

    items = [
        {
            "page": f.page,
            "text": f.text,
            "normalized": normalize_word(f.text, strip_diacritics),
            "conf": round(f.conf, 3),
            "bbox": list(f.bbox),
            "crop": f.crop_path,
        }
        for f in doc.flagged
    ]
    photo_list = sorted(p + 1 for p in photo_pages)
    summary = {
        "title": doc.title,
        "chapters": len(doc.chapters),
        "flagged_count": len(doc.flagged),
        "photo_pages": photo_list,
    }
    json_path.write_text(json.dumps({"summary": summary, "flags": items}, ensure_ascii=False, indent=2), encoding="utf-8")

    rows = "\n".join(
        f"<tr><td>{f.page}</td><td>{h(f.text)}</td><td>{h(normalize_word(f.text, strip_diacritics))}</td><td>{f.conf:.2f}</td>"
        + (f'<td><img src="{h(Path(f.crop_path).name)}" width="160"/></td>' if f.crop_path else "<td>–</td>")
        + "</tr>"
        for f in doc.flagged
    )
    photo_note = f'<p>صفحات صور (لا OCR): {", ".join(str(p) for p in photo_list) or "—"}</p>'
    html_text = f"""<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head><meta charset="utf-8"/><title>تقرير مراجعة OCR</title>
<style>body{{font-family:'Segoe UI',Arial,sans-serif;margin:2em;}} table{{border-collapse:collapse;width:100%;}}
th,td{{border:1px solid #ccc;padding:.4em;font-size:.9em;}} th{{background:#eee;}}</style></head>
<body>
<h1>تقرير مراجعة OCR — {h(doc.title or "بدون عنوان")}</h1>
<p>عدد الفصول: {len(doc.chapters)} — الكلمات منخفضة الثقة: {len(doc.flagged)}</p>
{photo_note}
<table><tr><th>صفحة</th><th>النص</th><th>النص المنسق</th><th>الثقة</th><th>قصّة</th></tr>{rows}</table>
</body></html>"""
    html_path.write_text(html_text, encoding="utf-8")
    log.info("report written: %s (+ .json)", html_path)
    return html_path
