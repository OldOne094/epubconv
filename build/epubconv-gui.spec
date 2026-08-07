# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec: epubconv-gui.exe (single-file, windowed GUI).

UI only; the heavy OCR/model resolution lives in the project and models are
resolved at runtime from the user's app-data dir (see models_bundler) so they
are NOT embedded here.

Usage:
    pyinstaller --clean --noconfirm build/epubconv-gui.spec
"""

import os

from PyInstaller.utils.hooks import (
    collect_data_files,
    collect_dynamic_libs,
    collect_submodules,
    copy_metadata,
)

# Project root (parent of the build dir).
project_root = os.path.abspath(os.path.join(SPECPATH, ".."))

# Entry hook script: bootstrap that imports the package (avoids running the
# package module as __main__, which breaks relative imports).
epubconv_gui = os.path.join(project_root, "build", "gui_launcher.py")

# Paddle stack ships many .py submodules, data files and .dll/.so that must be
# walked into the bundle. hooks-contrib already covers paddle/paddleocr for the
# most part, but we explicitly force-collect to be safe across versions.
paddle_data = collect_data_files("paddle")
paddle_libs = collect_dynamic_libs("paddle")
paddle_subs = collect_submodules("paddle")

ocr_data = collect_data_files("paddleocr")
ocr_libs = collect_dynamic_libs("paddleocr")
ocr_subs = collect_submodules("paddleocr")

paddlex_data = collect_data_files("paddlex")
paddlex_libs = collect_dynamic_libs("paddlex")
paddlex_subs = collect_submodules("paddlex")

fitz_data = collect_data_files("fitz")

# PaddleX validates installed deps via importlib.metadata.version() at pipeline
# creation time. The frozen env does not see site-packages, so we must ship every
# installed dist's metadata (dist-info) for those checks to pass. Copying only a
# handful is fragile: PaddleX iterates the full `paddlex` requirement list, so any
# missing dist (numpy/pyyaml/pillow/...) reads back as "not available" and aborts
# with "A dependency error occurred during pipeline creation". Collect ALL.
import importlib.metadata as _im

meta_datas = []
for _dist in _im.distributions():
    _name = _dist.metadata.get("Name")
    if not _name:
        continue
    try:
        _found = copy_metadata(_name)
        meta_datas += _found
    except Exception:
        pass

hiddenimports = (
    paddle_subs + ocr_subs + paddlex_subs + ["fitz", "fitz._fitz", "numpy", "PIL"]
)

binaries = paddle_libs + ocr_libs + paddlex_libs
datas = ocr_data + paddlex_data + paddle_data + fitz_data + meta_datas

a = Analysis(
    [epubconv_gui],
    pathex=[os.path.join(project_root, "src")],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="epubconv-gui",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    runtime_tmpdir=None,
    console=False,  # windowed GUI: no console window on Windows
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)