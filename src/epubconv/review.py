"""Stage R4: report -> human edit -> regenerate.

Gives a human-in-the-loop path to correct OCR output WITHOUT any automatic
text invention (no hallucination). The pipeline can persist the built document
(``--doc-json``) as an editable review: every word carries a "text_corrected"
field initialised to the original. A human edits that file, then we rebuild the
EPUB from the corrected words. Every applied change is tracked and reported.

CLI subcommands (epubconv-review):
  edit  <doc.json> <review.json>   - ensure every word has a text_corrected field
  build <review.json> <out.epub>   - apply corrections, rebuild EPUB, write changes
"""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

from .models import Chapter, Document, Flagged, OCRWord, Paragraph, TextLine

log = logging.getLogger(__name__)


def _word_json(w: OCRWord, corrected: str | None = None) -> dict:
    return {"text": w.text, "text_corrected": corrected, "bbox": list(w.bbox), "conf": w.conf}


def export_document(doc: Document) -> dict:
    """Serialize a Document into the editable review format (text_corrected=original)."""
    return {
        "meta": {"title": doc.title, "author": doc.author},
        "flagged": [
            {"page": f.page, "text": f.text, "conf": f.conf, "bbox": list(f.bbox), "crop": f.crop_path}
            for f in doc.flagged
        ],
        "chapters": [
            {
                "title": ch.title,
                "file": ch.file,
                "paragraphs": [
                    {
                        "kind": p.kind,
                        "lines": [
                            {
                                "bbox": list(ln.bbox),
                                "text": ln.text,
                                "min_conf": ln.min_conf,
                                "words": [_word_json(w, w.text) for w in ln.words],
                            }
                            for ln in p.lines
                        ],
                    }
                    for p in ch.paragraphs
                ],
            }
            for ch in doc.chapters
        ],
    }


def import_document(data: dict) -> Document:
    """Rebuild a Document from review data, applying text_corrected where present."""
    chapters: list[Chapter] = []
    for cj in data["chapters"]:
        paragraphs: list[Paragraph] = []
        for pj in cj["paragraphs"]:
            lines: list[TextLine] = []
            for lj in pj["lines"]:
                words: list[OCRWord] = []
                for wd in lj["words"]:
                    corrected = wd.get("text_corrected")
                    original = wd["text"]
                    if corrected is None:
                        text, conf = original, wd["conf"]
                    elif corrected == "":
                        continue  # explicit deletion
                    else:
                        # human-verified: corrected text is no longer low-confidence
                        text = corrected
                        conf = 1.0 if corrected != original else wd["conf"]
                    words.append(OCRWord(text=text, bbox=tuple(wd["bbox"]), conf=conf))
                lines.append(
                    TextLine(
                        words=words,
                        bbox=tuple(lj["bbox"]),
                        text=" ".join(w.text for w in words),
                        min_conf=min((w.conf for w in words), default=1.0),
                    )
                )
            paragraphs.append(Paragraph(lines=lines, kind=pj.get("kind", "body")))
        chapters.append(Chapter(title=cj["title"], paragraphs=paragraphs, file=cj.get("file", "")))
    flagged = [
        Flagged(page=f["page"], text=f["text"], conf=f["conf"], bbox=tuple(f["bbox"]), crop_path=f.get("crop"))
        for f in data.get("flagged", [])
    ]
    meta = data.get("meta", {})
    return Document(title=meta.get("title", ""), author=meta.get("author", ""), chapters=chapters, flagged=flagged)


def apply_review(data: dict) -> tuple[Document, list[dict]]:
    """Apply text_corrected edits; return (Document, changes list)."""
    doc = import_document(data)
    changes: list[dict] = []
    for ci, cj in enumerate(data["chapters"]):
        for pi, pj in enumerate(cj["paragraphs"]):
            for li, lj in enumerate(pj["lines"]):
                for wi, wd in enumerate(lj["words"]):
                    original = wd["text"]
                    corrected = wd.get("text_corrected")
                    if corrected is not None and corrected != original:
                        changes.append(
                            {
                                "chapter": ci,
                                "paragraph": pi,
                                "line": li,
                                "word": wi,
                                "original": original,
                                "corrected": corrected,
                                "conf": wd["conf"],
                            }
                        )
    return doc, changes


def write_changes_report(changes: list[dict], out_base: Path) -> Path:
    out_base.parent.mkdir(parents=True, exist_ok=True)
    path = Path(str(out_base) + ".changes.json")
    path.write_text(
        json.dumps({"count": len(changes), "changes": changes}, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return path


def build_review_file(review_path: Path, out_epub: Path, min_conf: float = 0.6, strip_diacritics: bool = True) -> list[dict]:
    """Apply a reviewed file, rebuild the EPUB, persist a changes report."""
    data = json.loads(Path(review_path).read_text(encoding="utf-8"))
    doc, changes = apply_review(data)
    from .epub_builder import build_epub

    build_epub(doc, out_epub, min_conf=min_conf, strip_diacritics=strip_diacritics)
    write_changes_report(changes, out_epub.with_suffix(""))
    log.info("review build: %d applied change(s) -> %s", len(changes), out_epub)
    return changes


def _edit_file(doc_path: Path, review_path: Path) -> None:
    data = json.loads(Path(doc_path).read_text(encoding="utf-8"))
    for cj in data["chapters"]:
        for pj in cj["paragraphs"]:
            for lj in pj["lines"]:
                for wd in lj["words"]:
                    wd.setdefault("text_corrected", wd["text"])
    Path(review_path).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    log.info("review edit: wrote %s (edit text_corrected, then run build)", review_path)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="epubconv-review", description="Human review -> regenerate (no auto-correction)")
    sub = p.add_subparsers(dest="cmd", required=True)

    pe = sub.add_parser("edit", help="ensure text_corrected fields exist")
    pe.add_argument("doc_json")
    pe.add_argument("review_json")

    pb = sub.add_parser("build", help="apply corrections + rebuild EPUB")
    pb.add_argument("review_json")
    pb.add_argument("out_epub")
    pb.add_argument("--min-conf", type=float, default=0.6)
    pb.add_argument("--keep-diacritics", action="store_true")

    args = p.parse_args(argv)
    if args.cmd == "edit":
        _edit_file(Path(args.doc_json), Path(args.review_json))
    elif args.cmd == "build":
        changes = build_review_file(
            Path(args.review_json), Path(args.out_epub), min_conf=args.min_conf, strip_diacritics=not args.keep_diacritics
        )
        print(f"[epubconv-review] applied {len(changes)} change(s) -> {args.out_epub}")
    return 0
