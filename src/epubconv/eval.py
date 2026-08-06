"""Stage R1: WER evaluation against a golden (transcription) corpus.

Compares the reconstructed OCR tokens per page against human ground-truth text
to produce a measurable baseline (Word Error Rate). This is what lets extraction
improvements (R2) be proven rather than eyeballed.

Golden format (JSON): { "<0-based page index>": "<reference text>", ... }

Both the reference and the OCR output are normalized the SAME way via
``arabic.normalize_word`` (diacritics stripped by default). This intentionally
isolates *extraction* error from the project's own normalization, so a merged
token (e.g. "مرحبابك" vs "مرحبا بك") shows up as a real WER cost.
"""

from __future__ import annotations

import argparse
import json
import logging
from html import escape as _h
from pathlib import Path

from .arabic import normalize_word
from .models import OCRWord
from .ocr import words_from_json

log = logging.getLogger(__name__)


def load_golden(path: Path) -> dict[int, str]:
    """Load a golden manifest: {0-based page index: reference text}.

    Non-integer keys (e.g. a "manifest" note) are ignored as metadata.
    """
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    out: dict[int, str] = {}
    for k, v in data.items():
        try:
            out[int(k)] = str(v)
        except (ValueError, TypeError):
            continue
    return out


def normalize_tokens(text: str, strip_diacritics: bool = True) -> list[str]:
    """Split + normalize a text into comparison tokens (empty tokens dropped)."""
    words = [normalize_word(t, strip_diacritics) for t in text.split()]
    return [w for w in words if w]


def word_levenshtein(ref: list[str], hyp: list[str]) -> int:
    """Token-level Levenshtein edit distance (edit distance over word lists)."""
    r, h = len(ref), len(hyp)
    dp = list(range(h + 1))
    for i in range(1, r + 1):
        prev = dp[0]
        dp[0] = i
        for j in range(1, h + 1):
            cur = dp[j]
            cost = 0 if ref[i - 1] == hyp[j - 1] else 1
            dp[j] = min(dp[j] + 1, dp[j - 1] + 1, prev + cost)
            prev = cur
    return dp[h]


def wer(hyp: list[str], ref: list[str]) -> float:
    """Word Error Rate = edits / len(ref); all-wrong if ref empty but hyp not."""
    if not ref:
        return 0.0 if not hyp else 1.0
    return word_levenshtein(ref, hyp) / len(ref)


def evaluate(
    golden: dict[int, str],
    hypothesis: dict[int, list[OCRWord]],
    strip_diacritics: bool = True,
) -> dict:
    """Score every golden page. Extra (non-golden) hypothesis pages are reported
    but excluded from WER (they have no reference to compare against)."""
    results: dict[int, dict] = {}
    for idx in sorted(golden):
        ref = normalize_tokens(golden[idx], strip_diacritics)
        hyp = ocr_words_to_tokens(hypothesis.get(idx, []), strip_diacritics)
        w = wer(hyp, ref)
        results[idx] = {
            "page": idx,
            "ref_words": len(ref),
            "hyp_words": len(hyp),
            "wer": round(w, 4),
            "accuracy": round(1 - w, 4),
        }
    ref_total = sum(r["ref_words"] for r in results.values())
    edit_total = sum(int(r["wer"] * r["ref_words"]) for r in results.values())
    micro_wer = (edit_total / ref_total) if ref_total else 0.0
    macro_wer = sum(r["wer"] for r in results.values()) / len(results) if results else 0.0
    extra = sorted(set(hypothesis) - set(golden))
    return {
        "pages": results,
        "n_pages": len(results),
        "ref_words": ref_total,
        "micro_wer": round(micro_wer, 4),
        "macro_wer": round(macro_wer, 4),
        "extra_pages": extra,
    }


def save_report(results: dict, out_base: Path) -> Path:
    """Persist the WER report as JSON + a small HTML table (project style)."""
    out_base.parent.mkdir(parents=True, exist_ok=True)
    json_path = Path(str(out_base) + ".json")
    html_path = Path(str(out_base) + ".html")
    json_path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")

    rows = "\n".join(
        f"<tr><td>{p['page']}</td><td>{p['ref_words']}</td><td>{p['hyp_words']}</td>"
        f"<td>{p['wer']:.3f}</td><td>{p['accuracy']:.3f}</td>"
        f'<td><div style="background:#eab308;width:{max(2, round(p["accuracy"]*100))}%;height:10px;direction:ltr"></div></td></tr>'
        for p in sorted(results["pages"].values(), key=lambda x: -x["wer"])
    )
    glow = "style=\"color:#34d399\"" if results["micro_wer"] < 0.1 else ""
    html = (
        "<!DOCTYPE html>\n<html lang=\"ar\" dir=\"rtl\">\n<head><meta charset=\"utf-8\"/>"
        "<title>تقرير التقييم WER</title>"
        "<style>body{font-family:'Segoe UI',Arial,sans-serif;margin:2em;}table{border-collapse:collapse;width:100%;}"
        "th,td{border:1px solid #ccc;padding:.4em;font-size:.9em;text-align:center;}th{background:#eee;}</style></head>\n"
        "<body><h1>تقرير تقييم الاستخراج (WER)</h1>"
        f"<p>الصفحات: {results['n_pages']} — كلمات المرجع: {results['ref_words']} — "
        f"<b {glow}>micro WER: {results['micro_wer']:.4f}</b> — macro WER: {results['macro_wer']:.4f}</p>"
        f"<p class=\"muted\">صفحات إضافية بلا مرجع (مستثناة): {', '.join(map(str, results['extra_pages'])) or '—'}</p>"
        "<table><tr><th>صفحة</th><th>كلمات المرجع</th><th>كلمات OCR</th><th>WER</th><th>الدقة</th><th>شريط</th></tr>"
        f"{rows}</table></body></html>"
    )
    html_path.write_text(html, encoding="utf-8")
    log.info("eval report written: %s (+ .json)", html_path)
    return html_path


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="epubconv-eval", description="WER evaluation of OCR output against a golden corpus"
    )
    p.add_argument("--golden", required=True, help="golden JSON {page_index: reference_text}")
    p.add_argument("--cache-dir", required=True, help="epubconv OCR cache dir (ocr_page_*.json)")
    p.add_argument("--out-prefix", default=None, help="output prefix (default: ./eval_report)")
    p.add_argument("--keep-diacritics", action="store_true", help="do not strip diacritics when normalizing")
    args = p.parse_args(argv)

    golden = load_golden(Path(args.golden))
    hyp = load_page_words(Path(args.cache_dir))
    results = evaluate(golden, hyp, strip_diacritics=not args.keep_diacritics)
    base = Path(args.out_prefix) if args.out_prefix else Path("eval_report")
    save_report(results, base)
    print(
        f"[epubconv-eval] pages={results['n_pages']} ref_words={results['ref_words']} "
        f"micro_wer={results['micro_wer']:.4f} macro_wer={results['macro_wer']:.4f}"
    )
    print(f"[epubconv-eval] report: {base}.html (+ .json)")
    return 0

    return word_levenshtein(ref, hyp) / len(ref)


def ocr_words_to_tokens(words: list[OCRWord], strip_diacritics: bool = True) -> list[str]:
    """Build comparison tokens from detected OCR words (glued tokens kept whole)."""
    toks = [normalize_word(w.text, strip_diacritics) for w in words]
    return [t for t in toks if t]


def load_page_words(cache_dir: Path) -> dict[int, list[OCRWord]]:
    """Load per-page OCR words from an epubconv cache dir (ocr_page_*.json)."""
    out: dict[int, list[OCRWord]] = {}
    for f in sorted(cache_dir.glob("ocr_page_*.json")):
        idx = int(f.stem.rsplit("_", 1)[1])
        try:
            out[idx] = words_from_json(json.loads(f.read_text(encoding="utf-8")))
        except (ValueError, KeyError, json.JSONDecodeError) as exc:
            log.warning("skipping corrupt cache file %s: %s", f, exc)
    return out
