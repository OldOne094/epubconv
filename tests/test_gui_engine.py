"""Unit tests for the GUI facade (EngineFacade). No OCR / tkinter required.

The heavy core functions ``convert`` and ``build_review_file`` are stubbed so
these tests only exercise option marshalling, threading, callbacks, and the
result mapping — deterministically and offline.
"""

import threading

from epubconv.pipeline import ConvertResult
from epubconv.ui.core_engine import ConvertJobResult, ConvertOptions, EngineFacade, ReviewBuildOptions


def _wait(facade: EngineFacade) -> None:
    facade.wait(timeout=5)


def test_convert_done_report(monkeypatch):
    events = {}
    done_box = {}

    monkeypatch.setattr(
        "epubconv.ui.core_engine.convert",
        lambda **kw: ConvertResult(
            epub_path="out/a.epub",
            report_path="out/a_review.html",
            pages=10,
            chapters=2,
            flagged=3,
            duration_s=12.5,
        ),
    )

    facade = EngineFacade(
        on_progress=lambda m, f: events.setdefault("prog", []).append(f),
        on_done=lambda r: done_box.__setitem__("result", r),
        on_error=lambda e: done_box.__setitem__("error", e),
    )
    facade.run_convert(ConvertOptions(input_path="in.pdf", output_path="out/a.epub", title="كتاب"))
    _wait(facade)
    assert "result" in done_box and "error" not in done_box
    res = done_box["result"]
    assert isinstance(res, ConvertJobResult)
    assert res.pages == 10 and res.chapters == 2 and res.report_path == "out/a_review.html"
    assert events["prog"][0] == 0.0 and events["prog"][-1] == 1.0


def test_convert_forwards_exclude_and_min_conf(monkeypatch):
    captured = {}

    def fake_convert(**kw):
        captured.update(kw)
        return ConvertResult(
            epub_path="o.epub", report_path="r.html", pages=1, chapters=1, flagged=0, duration_s=1.0
        )

    monkeypatch.setattr("epubconv.ui.core_engine.convert", fake_convert)
    facade = EngineFacade(on_done=lambda r: None)
    facade.run_convert(
        ConvertOptions(
            input_path="in.pdf", output_path="o.epub",             exclude_pages=[2, 5], min_conf=0.7, workers=1
        )
    )
    _wait(facade)
    assert captured["exclude_pages"] == {2, 5}
    assert captured["min_conf"] == 0.7
    assert captured["workers"] == 1


def test_convert_forwards_cache_and_progress_callback(monkeypatch):
    captured = {}
    progress = []

    def fake_convert(**kw):
        captured.update(kw)
        # Emulate a 3-page OCR run through the callback the facade set up.
        on_page = kw["on_page"]
        for done in range(1, 4):
            on_page(done, 3)
        return ConvertResult(
            epub_path="o.epub", report_path="r.html", pages=3, chapters=1, flagged=0, duration_s=2.0
        )

    monkeypatch.setattr("epubconv.ui.core_engine.convert", fake_convert)
    facade = EngineFacade(on_progress=lambda m, f: progress.append((m, f)), on_done=lambda r: None)
    facade.run_convert(ConvertOptions(input_path="in.pdf", output_path="o.epub", cache_dir="cachedir"))
    _wait(facade)
    # cache_dir is forwarded straight to the pipeline.
    assert captured["cache_dir"] == "cachedir"
    # on_page was wired: progress fractions span the 0..1 range.
    fracs = [f for _, f in progress]
    assert 0.0 in fracs
    assert 1.0 in fracs
    assert any(0.0 < f < 1.0 for f in fracs)


def test_review_build_reports_changes(monkeypatch):
    done_box = {}
    monkeypatch.setattr(
        "epubconv.ui.core_engine.build_review_file", lambda review_path, out_epub, min_conf, strip_diacritics: [1, 2]
    )
    facade = EngineFacade(on_done=lambda r: done_box.__setitem__("result", r))
    facade.run_review_build(ReviewBuildOptions(doc_json="r.json", out_epub="o.epub"))
    _wait(facade)
    assert done_box["result"]["ReviewBuild"]["changes"] == 2


def test_convert_error_surfaces(monkeypatch):
    err_box = {}

    def boom(**kw):
        raise RuntimeError("فشل OCR")

    monkeypatch.setattr("epubconv.ui.core_engine.convert", boom)
    facade = EngineFacade(on_error=lambda e: err_box.__setitem__("err", e))
    facade.run_convert(ConvertOptions(input_path="in.pdf", output_path="o.epub"))
    _wait(facade)
    assert "err" in err_box
    assert str(err_box["err"]) == "فشل OCR"