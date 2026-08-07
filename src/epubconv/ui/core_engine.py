"""GUI layer: a thin, thread-safe facade over the core pipeline.

Long-running jobs (OCR conversion, review re-build) run on a worker thread so
the UI never freezes; progress/completion/errors are reported via callbacks that
the caller may marshal onto the UI thread. This layer never invents text or
alters the pipeline — it only marshals options and surfaces results.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass, field
from pathlib import Path

from ..pipeline import ConvertResult, convert
from ..review import build_review_file

log = logging.getLogger(__name__)


@dataclass
class ConvertOptions:
    """Mirrors the CLI flags a normal user can meaningfully change."""

    input_path: str | Path
    output_path: str | Path
    dpi: int = 300
    min_conf: float = 0.6
    workers: int = 1
    cache_dir: str | Path | None = None
    doc_json: str | Path | None = None
    exclude_pages: list[int] = field(default_factory=list)
    title: str | None = None
    author: str | None = None
    strip_diacritics: bool = True


@dataclass
class ReviewBuildOptions:
    """Options for re-building an EPUB from a reviewed doc JSON."""

    doc_json: str | Path
    out_epub: str | Path
    min_conf: float = 0.6
    strip_diacritics: bool = True


class EngineFacade:
    """Runs core jobs on a background thread and reports progress through
    callbacks. Safe to call from the UI thread."""

    def __init__(self, on_progress=None, on_done=None, on_error=None) -> None:
        # Callbacks are invoked from the worker thread; the UI must marshal them.
        self.on_progress = on_progress or (lambda message, fraction: None)
        self.on_done = on_done or (lambda result: None)
        self.on_error = on_error or (lambda exc: None)
        self._thread: threading.Thread | None = None

    def run_convert(self, opts: ConvertOptions) -> None:
        def _worker() -> None:
            try:
                self.on_progress("بدء التحليل — جارٍ فحص الملف...", 0.0)

                def _page(done: int, total: int) -> None:
                    frac = done / total if total else 1.0
                    self.on_progress(f"OCR الصفحة {done}/{total}", frac)

                result = convert(
                    input_path=opts.input_path,
                    output_path=opts.output_path,
                    dpi=opts.dpi,
                    min_conf=opts.min_conf,
                    workers=opts.workers,
                    cache_dir=opts.cache_dir,
                    doc_json=opts.doc_json,
                    exclude_pages=set(opts.exclude_pages),
                    title=opts.title,
                    author=opts.author,
                    strip_diacritics=opts.strip_diacritics,
                    on_page=_page,
                )
                self.on_progress("اكتمل — جاهز للفتح", 1.0)
                self.on_done(ConvertJobResult.from_core(result))
            except Exception as exc:  # noqa: BLE001
                log.exception("GUI conversion job failed")
                self.on_error(exc)

        self._thread = threading.Thread(target=_worker, daemon=True, name="epubconv-convert")
        self._thread.start()

    def wait(self, timeout: float | None = None) -> None:
        """Block until the current job's worker thread finishes (used by tests)."""
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout)

    def run_review_build(self, opts: ReviewBuildOptions) -> None:
        def _worker() -> None:
            try:
                self.on_progress("إعادة بناء EPUB من المراجعة...", 0.5)
                changes = build_review_file(
                    review_path=Path(opts.doc_json),
                    out_epub=Path(opts.out_epub),
                    min_conf=opts.min_conf,
                    strip_diacritics=opts.strip_diacritics,
                )
                self.on_progress("اكتمل", 1.0)
                self.on_done({"ReviewBuild": {"changes": len(changes), "epub": str(opts.out_epub)}})
            except Exception as exc:  # noqa: BLE001
                log.exception("GUI review build failed")
                self.on_error(exc)

        self._thread = threading.Thread(target=_worker, daemon=True, name="epubconv-review-build")
        self._thread.start()


@dataclass
class ConvertJobResult:
    """User-facing summary of a finished conversion."""

    epub_path: str
    report_path: str
    pages: int
    chapters: int
    flagged: int
    duration_s: float

    @classmethod
    def from_core(cls, cr: ConvertResult) -> "ConvertJobResult":
        return cls(
            epub_path=str(cr.epub_path),
            report_path=str(cr.report_path),
            pages=cr.pages,
            chapters=cr.chapters,
            flagged=cr.flagged,
            duration_s=cr.duration_s,
        )