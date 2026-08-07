"""CLI entry point: epubconv --input <f> --output <out.epub> [options]."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from . import __version__


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="epubconv", description="Arabic OCR -> EPUB3 (deterministic, no hallucination)")
    p.add_argument("--input", "-i", required=True, help="input PDF or image (JPG/PNG/BMP/TIFF)")
    p.add_argument("--output", "-o", required=True, help="output .epub file")
    p.add_argument("--dpi", type=int, default=300, help="rasterization DPI for PDFs (default 300)")
    p.add_argument("--min-conf", type=float, default=0.6, help="below this confidence -> flag in review report (default 0.6)")
    p.add_argument("--use-gpu", action="store_true", help="use GPU for OCR if available (PaddleOCR)")
    p.add_argument("--lang", default="ar", help="PaddleOCR language code (default ar)")
    p.add_argument("--debug-dir", help="directory for debug images + low-confidence crops")
    p.add_argument("--workers", type=int, default=1, help="parallel OCR worker processes (default 1; 4 recommended for large books)")
    p.add_argument("--cache-dir", help="directory for per-page OCR cache (enables resume)")
    p.add_argument("--keep-diacritics", action="store_true", help="do not strip Arabic diacritics")
    p.add_argument(
        "--split-glued",
        action="store_true",
        help="split glued Arabic tokens at known particle prefixes (e.g. باليوم -> ب اليوم); "
        "conservative, opt-in — default keeps glued tokens verbatim (no-hallucination)",
    )
    p.add_argument("--doc-json", help="also export the built document as an editable review JSON (R4)")
    p.add_argument("--title", help="book title for EPUB metadata (overrides the first chapter heading)")
    p.add_argument("--author", help="author name for EPUB metadata (DC:creator)")
    p.add_argument(
        "--exclude-pages",
        help="comma-separated 1-based page numbers to exclude from OCR and output (e.g. duplicate cover)",
    )
    p.add_argument("--log-level", default="INFO", choices=["DEBUG", "INFO", "WARNING", "ERROR"])
    p.add_argument("--version", action="version", version=f"epubconv {__version__}")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    from .logging_setup import setup_logging

    listener = setup_logging(log_path=Path("epubconv.log"), level=getattr(logging, args.log_level))
    try:
        from .pipeline import convert

        exclude_pages = set()
        if args.exclude_pages:
            exclude_pages = {int(p) - 1 for p in args.exclude_pages.split(",") if p.strip()}

        result = convert(
            input_path=args.input,
            output_path=args.output,
            dpi=args.dpi,
            min_conf=args.min_conf,
            use_gpu=args.use_gpu,
            lang=args.lang,
            debug_dir=args.debug_dir,
            strip_diacritics=not args.keep_diacritics,
            workers=args.workers,
            cache_dir=args.cache_dir,
            doc_json=args.doc_json,
            exclude_pages=exclude_pages,
            title=args.title,
            author=args.author,
            split_glued=args.split_glued,
        )
        print(f"[epubconv] done in {result.duration_s:.1f}s")
        print(f"[epubconv] pages={result.pages} chapters={result.chapters} flagged={result.flagged}")
        print(f"[epubconv] epub : {result.epub_path}")
        print(f"[epubconv] report: {result.report_path}")
        if args.doc_json:
            print(f"[epubconv] review: edit text_corrected in {args.doc_json} then run:")
            print(f'[epubconv]   epubconv-review edit "{args.doc_json}" "{args.doc_json}"')
            print(f'[epubconv]   epubconv-review build "{args.doc_json}" "{result.epub_path}"')
        return 0
    except Exception as exc:  # surface user-facing error
        import traceback

        logging.getLogger("epubconv").error("conversion failed: %s", exc)
        if args.log_level == "DEBUG":
            traceback.print_exc()
        print(f"[epubconv] error: {exc}", file=sys.stderr)
        return 1
    finally:
        listener.stop()