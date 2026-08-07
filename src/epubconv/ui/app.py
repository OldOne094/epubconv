"""Simple Arabic tkinter front-end for epubconv.

Single-window workflow: pick a source file -> set output/title/author ->
press "تحويل" -> follow the progress bar + log -> open the produced EPUB or
the review report. All heavy work runs on a worker thread via ``EngineFacade``;
the UI only marshals callbacks onto the tkinter main loop.
"""

from __future__ import annotations

import logging
import os
import subprocess
import sys
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from . import locales as L
from .core_engine import ConvertJobResult, ConvertOptions, EngineFacade

log = logging.getLogger(__name__)


def _open_file(path: str) -> None:
    """Open a file with the OS default app, cross-platform best-effort."""
    try:
        if sys.platform.startswith("win"):
            os.startfile(path)  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
    except OSError:
        log.warning("could not open %s", path)


class EpubConvApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title(L.APP_TITLE)
        self.geometry(L.WINDOW_SIZE)
        self.configure(bg="#f5f5f5")
        self._busy = False

        self.input_var = tk.StringVar()
        self.output_var = tk.StringVar()
        self.title_var = tk.StringVar()
        self.author_var = tk.StringVar()
        self.min_conf_var = tk.DoubleVar(value=0.6)
        self.workers_var = tk.IntVar(value=1)
        self.keep_diacritics_var = tk.BooleanVar(value=False)
        self.use_cache_var = tk.BooleanVar(value=True)

        self.engine = EngineFacade(
            on_progress=self._on_progress,
            on_done=self._on_done,
            on_error=self._on_error,
        )
        self._result: ConvertJobResult | None = None
        self._last_paint = 0.0

        self._build_widgets()
        self._log(L.APP_TITLE)
        self._log("مرحباً — اختر ملف PDF أو صورة للبدء.")

    # ------------------------------------------------------------------ UI --
    def _build_widgets(self) -> None:
        pad = {"padx": 10, "pady": 4}
        main = ttk.Frame(self, padding=12)
        main.pack(fill=tk.BOTH, expand=True)
        main.columnconfigure(1, weight=1)

        row = 0

        ttk.Label(main, text=L.L_INPUT).grid(row=row, column=0, sticky="w", **pad)
        ttk.Entry(main, textvariable=self.input_var).grid(row=row, column=1, sticky="ew", **pad)
        ttk.Button(main, text=L.L_INPUT_BROWSE, command=self._pick_input).grid(row=row, column=2, **pad)
        row += 1

        ttk.Label(main, text=L.L_OUTPUT).grid(row=row, column=0, sticky="w", **pad)
        ttk.Entry(main, textvariable=self.output_var).grid(row=row, column=1, sticky="ew", **pad)
        ttk.Button(main, text=L.L_OUTPUT_BROWSE, command=self._pick_output).grid(row=row, column=2, **pad)
        row += 1

        ttk.Label(main, text=L.L_TITLE).grid(row=row, column=0, sticky="w", **pad)
        ttk.Entry(main, textvariable=self.title_var).grid(row=row, column=1, columnspan=2, sticky="ew", **pad)
        row += 1

        ttk.Label(main, text=L.L_AUTHOR).grid(row=row, column=0, sticky="w", **pad)
        ttk.Entry(main, textvariable=self.author_var).grid(row=row, column=1, columnspan=2, sticky="ew", **pad)
        row += 1

        opt = ttk.Frame(main)
        opt.grid(row=row, column=0, columnspan=3, sticky="w", **pad)
        ttk.Label(opt, text=L.L_MIN_CONF).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Scale(opt, from_=0.3, to=0.95, variable=self.min_conf_var, orient=tk.HORIZONTAL, length=160).pack(
            side=tk.LEFT
        )
        ttk.Label(opt, text="0.6").pack(side=tk.LEFT, padx=6)
        ttk.Checkbutton(opt, text=L.L_KEEP_DIACRITICS, variable=self.keep_diacritics_var).pack(side=tk.LEFT, padx=12)
        ttk.Checkbutton(opt, text=L.L_USE_CACHE, variable=self.use_cache_var).pack(side=tk.LEFT, padx=4)
        row += 1

        btn_row = ttk.Frame(main)
        btn_row.grid(row=row, column=0, columnspan=3, sticky="w", **pad)
        self.run_btn = ttk.Button(btn_row, text=L.L_RUN, command=self._run)
        self.run_btn.pack(side=tk.LEFT, padx=(0, 8))
        self.cancel_btn = ttk.Button(btn_row, text=L.L_CANCEL, command=self._cancel, state=tk.DISABLED)
        self.cancel_btn.pack(side=tk.LEFT, padx=(0, 8))
        self.open_epub_btn = ttk.Button(btn_row, text=L.L_OPEN_EPUB, command=self._open_epub, state=tk.DISABLED)
        self.open_epub_btn.pack(side=tk.LEFT, padx=(0, 8))
        self.open_report_btn = ttk.Button(
            btn_row, text=L.L_OPEN_REPORT, command=self._open_report, state=tk.DISABLED
        )
        self.open_report_btn.pack(side=tk.LEFT)
        row += 1

        self.progress = ttk.Progressbar(main, mode="determinate", maximum=100)
        self.progress.grid(row=row, column=0, columnspan=2, sticky="ew", padx=10, pady=8)
        self.progress_label = ttk.Label(main, text="0%", width=6, anchor="e")
        self.progress_label.grid(row=row, column=2, sticky="e", padx=(0, 10))
        row += 1

        ttk.Label(main, text=L.L_LOG).grid(row=row, column=0, sticky="w", **pad)
        row += 1

        self.log_text = tk.Text(main, height=12, wrap=tk.WORD, state=tk.DISABLED, bg="#fafafa")
        self.log_text.grid(row=row, column=0, columnspan=3, sticky="nsew", padx=10, pady=4)
        main.rowconfigure(row, weight=1)

    # ------------------------------------------------------------ actions --
    def _pick_input(self) -> None:
        path = filedialog.askopenfilename(title="اختر الملف", filetypes=L.FILTER_FILES)
        if not path:
            return
        self.input_var.set(path)
        # Default output next to the source unless already set.
        if not self.output_var.get():
            p = Path(path)
            self.output_var.set(str(p.with_suffix(".epub")))

    def _pick_output(self) -> None:
        path = filedialog.asksaveasfilename(title="حفظ باسم", defaultextension=".epub", filetypes=[("EPUB", "*.epub")])
        if path:
            self.output_var.set(path)

    @staticmethod
    def _cache_dir_for(src: str) -> Path:
        """App-data cache dir keyed by the source filename for OCR resume."""
        base = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / ".epubconv"))) / "epubconv" / "cache"
        slug = Path(src).stem
        safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in slug) or "book"
        return base / safe

    def _run(self) -> None:
        if self._busy:
            messagebox.showwarning(L.APP_TITLE, L.MSG_BUSY)
            return
        src = self.input_var.get().strip()
        out = self.output_var.get().strip()
        if not src:
            messagebox.showwarning(L.APP_TITLE, L.MSG_SELECT_INPUT)
            return
        if not out:
            messagebox.showwarning(L.APP_TITLE, L.MSG_SELECT_OUTPUT)
            return
        if not out.lower().endswith(".epub"):
            out += ".epub"

        self._result = None
        self.open_epub_btn.config(state=tk.DISABLED)
        self.open_report_btn.config(state=tk.DISABLED)
        self.progress["value"] = 0
        self.progress_label.config(text="0%")
        self._busy = True
        self.run_btn.config(state=tk.DISABLED)
        self.cancel_btn.config(state=tk.NORMAL)
        self._log(L.MSG_STARTING)

        cache_dir = self._cache_dir_for(src) if self.use_cache_var.get() else None
        if cache_dir:
            self._log(L.MSG_CACHE_DIR.format(path=cache_dir))

        opts = ConvertOptions(
            input_path=src,
            output_path=out,
            min_conf=round(self.min_conf_var.get(), 2),
            workers=self.workers_var.get(),
            title=self.title_var.get().strip() or None,
            author=self.author_var.get().strip() or None,
            strip_diacritics=not self.keep_diacritics_var.get(),
            cache_dir=cache_dir,
        )
        self.engine.run_convert(opts)

    def _cancel(self) -> None:
        # The core pipeline is not cooperatively cancellable mid-OCR; we mark the
        # UI as idle again and let the worker thread finish safely in the background.
        self._busy = False
        self.run_btn.config(state=tk.NORMAL)
        self.cancel_btn.config(state=tk.DISABLED)
        self._log("طُلب الإيقاف — الجولة الحالية تكتمل ثم يمكنك إعادة التشغيل.")

    def _open_epub(self) -> None:
        if self._result:
            _open_file(self._result.epub_path)

    def _open_report(self) -> None:
        if self._result:
            _open_file(self._result.report_path)

    # -------------------------------------------------------- thread bridge --
    def _on_progress(self, message: str, fraction: float) -> None:
        # Throttle repaints to ~12/s so a flood of page callbacks doesn't make
        # the UI laggy, while the bar still tracks progress smoothly.
        def _apply() -> None:
            now = time.monotonic()
            if now - self._last_paint < 0.08 and fraction < 1.0:
                return
            self._last_paint = now
            pct = max(0, min(100, int(round(fraction * 100))))
            self.progress.configure(value=pct)
            self.progress_label.config(text=f"{pct}%")
            self._log(message)

        self.after(0, _apply)

    def _on_done(self, result) -> None:
        def _apply() -> None:
            self._busy = False
            self.run_btn.config(state=tk.NORMAL)
            self.cancel_btn.config(state=tk.DISABLED)
            if isinstance(result, ConvertJobResult):
                self._result = result
                self.progress["value"] = 100
                self.progress_label.config(text="100%")
                self.open_epub_btn.config(state=tk.NORMAL)
                self.open_report_btn.config(state=tk.NORMAL)
                self._log(f"{L.MSG_DONE} {result.epub_path}")
                self._log(f"صفحات: {result.pages} · فصول: {result.chapters} · كلمات مرفوضة: {result.flagged} · {result.duration_s:.0f}s")
            else:
                self._log("اكتملت إعادة البناء: " + str(result))

        self.after(0, _apply)

    def _on_error(self, exc: Exception) -> None:
        def _apply() -> None:
            self._busy = False
            self.run_btn.config(state=tk.NORMAL)
            self.cancel_btn.config(state=tk.DISABLED)
            self._log(L.MSG_ERROR.format(error=exc))
            messagebox.showerror(L.APP_TITLE, L.MSG_ERROR.format(error=exc))

        self.after(0, _apply)

    def _log(self, message: str) -> None:
        self.log_text.config(state=tk.NORMAL)
        self.log_text.insert(tk.END, message + "\n")
        self.log_text.see(tk.END)
        self.log_text.config(state=tk.DISABLED)


def main() -> int:
    app = EpubConvApp()
    app.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())