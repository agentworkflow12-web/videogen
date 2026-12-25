# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec.

One executable, ``videogen``:

* ``videogen build script.txt -o movie.mp4``   - command line
* double click it                              - opens the GUI window

Run:  pyinstaller videogen.spec --noconfirm
"""
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

ROOT = Path(SPECPATH)

datas = []
for pkg in ("imageio_ffmpeg", "edge_tts", "certifi"):
    try:
        datas += collect_data_files(pkg)
    except Exception:
        pass

fonts_dir = ROOT / "assets" / "fonts"
if fonts_dir.is_dir():
    for f in sorted(fonts_dir.glob("*")):
        if f.suffix.lower() in {".ttf", ".otf", ".ttc"}:
            datas.append((str(f), "videogen/fonts"))

hidden = ["PIL._tkinter_finder"]
for pkg in ("edge_tts", "aiohttp", "certifi"):
    try:
        hidden += collect_submodules(pkg)
    except Exception:
        pass

a = Analysis(
    ["entry_cli.py"],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=hidden,
    hookspath=[],
    runtime_hooks=[],
    excludes=["matplotlib", "scipy", "pandas", "pytest", "IPython", "notebook",
              "PyQt5", "PyQt6", "PySide2", "PySide6", "wx"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="videogen",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
)

coll = COLLECT(
    exe, a.binaries, a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="videogen",
)
