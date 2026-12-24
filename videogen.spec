# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec.

Builds two programs into ``dist/videogen/``:

* ``videogen``   - console binary for scripts and terminals
* ``VideoGen``   - windowed binary, double-click to open the GUI

Run:  pyinstaller videogen.spec --noconfirm
"""
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

ROOT = Path(SPECPATH)

# --- shared payload -------------------------------------------------------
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

EXCLUDES = ["matplotlib", "scipy", "pandas", "pytest", "IPython", "notebook",
            "PyQt5", "PyQt6", "PySide2", "PySide6", "wx"]


def analyse(script: str) -> Analysis:
    return Analysis(
        [script],
        pathex=[str(ROOT)],
        binaries=[],
        datas=list(datas),
        hiddenimports=list(hidden),
        hookspath=[],
        runtime_hooks=[],
        excludes=EXCLUDES,
        noarchive=False,
    )


a_cli = analyse("entry_cli.py")
a_gui = analyse("entry_gui.py")

pyz_cli = PYZ(a_cli.pure)
pyz_gui = PYZ(a_gui.pure)

exe_cli = EXE(
    pyz_cli, a_cli.scripts, [],
    exclude_binaries=True,
    name="videogen",
    debug=False, bootloader_ignore_signals=False, strip=False, upx=True,
    console=True,
)

exe_gui = EXE(
    pyz_gui, a_gui.scripts, [],
    exclude_binaries=True,
    name="VideoGen",
    debug=False, bootloader_ignore_signals=False, strip=False, upx=True,
    console=False,
)

coll = COLLECT(
    exe_cli, a_cli.binaries, a_cli.datas,
    exe_gui, a_gui.binaries, a_gui.datas,
    strip=False, upx=True, upx_exclude=[],
    name="videogen",
)
