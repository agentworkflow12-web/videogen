"""Font discovery for multilingual text rendering.

The renderer must be able to draw Urdu, Arabic, Hindi, Chinese, Japanese,
Cyrillic and Latin text without the user installing anything.  We look for
bundled fonts first, then fall back to whatever the operating system ships.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from functools import lru_cache
from pathlib import Path

FONT_EXTS = {".ttf", ".otf", ".ttc", ".otc"}

# ---------------------------------------------------------------------------
# language -> script
# ---------------------------------------------------------------------------
_LANG_SCRIPT = {
    # Arabic script
    "ur": "arabic", "ar": "arabic", "fa": "arabic", "ps": "arabic",
    "sd": "arabic", "ug": "arabic", "ku": "arabic", "bal": "arabic",
    # Indic
    "hi": "devanagari", "mr": "devanagari", "ne": "devanagari", "sa": "devanagari",
    "bn": "bengali", "as": "bengali",
    "pa": "gurmukhi",
    "gu": "gujarati",
    "ta": "tamil",
    "te": "telugu",
    "kn": "kannada",
    "ml": "malayalam",
    "si": "sinhala",
    "th": "thai",
    "lo": "lao",
    "my": "myanmar",
    "km": "khmer",
    # CJK
    "zh": "cjk", "ja": "cjk", "ko": "cjk",
    # Other
    "he": "hebrew", "yi": "hebrew",
    "ru": "cyrillic", "uk": "cyrillic", "bg": "cyrillic", "sr": "cyrillic",
    "el": "greek",
    "am": "ethiopic", "ti": "ethiopic",
    "ka": "georgian",
    "hy": "armenian",
}

# script -> ordered list of font family name fragments to look for
_SCRIPT_FAMILIES = {
    "arabic": [
        "NotoNastaliqUrdu", "Noto Naskh Arabic", "NotoNaskhArabic",
        "Noto Sans Arabic", "NotoSansArabic", "NotoNaskhArabicUI",
        "Scheherazade", "Amiri", "DejaVuSans",
    ],
    "devanagari": ["NotoSansDevanagari", "Noto Sans Devanagari", "Mangal", "Lohit-Devanagari"],
    "bengali": ["NotoSansBengali", "Noto Sans Bengali", "Lohit-Bengali", "Vrinda"],
    "gurmukhi": ["NotoSansGurmukhi", "Noto Sans Gurmukhi", "Lohit-Gurmukhi", "Raavi"],
    "gujarati": ["NotoSansGujarati", "Noto Sans Gujarati", "Lohit-Gujarati", "Shruti"],
    "tamil": ["NotoSansTamil", "Noto Sans Tamil", "Lohit-Tamil", "Latha"],
    "telugu": ["NotoSansTelugu", "Noto Sans Telugu", "Lohit-Telugu", "Gautami"],
    "kannada": ["NotoSansKannada", "Noto Sans Kannada", "Lohit-Kannada", "Tunga"],
    "malayalam": ["NotoSansMalayalam", "Noto Sans Malayalam", "Lohit-Malayalam", "Kartika"],
    "sinhala": ["NotoSansSinhala", "Noto Sans Sinhala", "LKLUG"],
    "thai": ["NotoSansThai", "Noto Sans Thai", "Loma", "Garuda"],
    "lao": ["NotoSansLao", "Noto Sans Lao", "DokChampa"],
    "myanmar": ["NotoSansMyanmar", "Noto Sans Myanmar", "Padauk"],
    "khmer": ["NotoSansKhmer", "Noto Sans Khmer", "KhmerOS"],
    "cjk": [
        "NotoSansCJKsc", "NotoSansCJK", "NotoSansSC", "NotoSansJP", "NotoSansKR",
        "Noto Sans CJK SC", "Noto Sans SC", "SourceHanSans", "Yu Gothic",
        "Microsoft YaHei", "Meiryo", "Malgun Gothic", "PingFang",
    ],
    "hebrew": ["NotoSansHebrew", "Noto Sans Hebrew", "DejaVuSans"],
    "cyrillic": ["NotoSans", "Noto Sans", "DejaVuSans", "LiberationSans"],
    "greek": ["NotoSans", "Noto Sans", "DejaVuSans", "LiberationSans"],
    "ethiopic": ["NotoSansEthiopic", "Noto Sans Ethiopic", "Abyssinica"],
    "georgian": ["NotoSansGeorgian", "Noto Sans Georgian", "Sylfaen"],
    "armenian": ["NotoSansArmenian", "Noto Sans Armenian", "Sylfaen"],
    "latin": ["NotoSans", "Noto Sans", "DejaVuSans", "LiberationSans", "Arial", "SegoeUI"],
}

# Fonts that handle Latin/digits well next to a complex script.
LATIN_STACK = ["NotoSans", "Noto Sans", "DejaVuSans", "LiberationSans", "Arial"]

RTL_SCRIPTS = {"arabic", "hebrew"}


def script_for(lang: str | None) -> str:
    if not lang:
        return "latin"
    return _LANG_SCRIPT.get(lang.split("-")[0].lower(), "latin")


def is_rtl(lang: str | None) -> bool:
    return script_for(lang) in RTL_SCRIPTS


# ---------------------------------------------------------------------------
# font search paths
# ---------------------------------------------------------------------------
def _search_dirs() -> list[Path]:
    dirs: list[Path] = []

    env = os.environ.get("VIDEOGEN_FONTS")
    if env:
        dirs += [Path(p) for p in env.split(os.pathsep) if p]

    here = Path(__file__).resolve().parent
    dirs += [here / "fonts", here.parent / "assets" / "fonts"]

    if sys.platform.startswith("win"):
        windir = os.environ.get("WINDIR", r"C:\Windows")
        dirs += [Path(windir) / "Fonts",
                 Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Windows" / "Fonts"]
    elif sys.platform == "darwin":
        dirs += [Path("/System/Library/Fonts"), Path("/Library/Fonts"),
                 Path.home() / "Library" / "Fonts"]
    else:
        dirs += [Path("/usr/share/fonts"), Path("/usr/local/share/fonts"),
                 Path.home() / ".fonts", Path.home() / ".local" / "share" / "fonts"]

    return [d for d in dirs if d and d.is_dir()]


MAX_FONT_DEPTH = 3
FONT_SCAN_BUDGET = 8.0          # seconds


@lru_cache(maxsize=1)
def _index() -> list[tuple[str, Path]]:
    """[(normalised_stem, path)] for every font file we can see.

    Uses ``os.walk`` with ``followlinks=False`` and a depth cap.  A plain
    ``rglob`` can loop forever on Windows, where the font folders contain
    junctions, and it made ``videogen doctor`` hang on CI machines.
    """
    out: list[tuple[str, Path]] = []
    seen: set[str] = set()
    started = time.monotonic()

    for root in _search_dirs():
        if time.monotonic() - started > FONT_SCAN_BUDGET:
            break
        try:
            for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
                depth = len(Path(dirpath).relative_to(root).parts)
                if depth >= MAX_FONT_DEPTH:
                    dirnames[:] = []
                # never descend into anything that is a link or a junction
                dirnames[:] = [d for d in dirnames if not os.path.islink(os.path.join(dirpath, d))]
                for name in filenames:
                    if Path(name).suffix.lower() in FONT_EXTS:
                        full = Path(dirpath) / name
                        key = str(full).lower()
                        if key in seen:
                            continue
                        seen.add(key)
                        out.append((_norm(Path(name).stem), full))
                if time.monotonic() - started > FONT_SCAN_BUDGET:
                    break
        except (PermissionError, OSError, ValueError):
            continue
    return out


# Per-language overrides so Urdu gets Nastaliq while Arabic/Persian get Naskh.
_LANG_FAMILY_OVERRIDE = {
    "ur": ["NotoNastaliqUrdu", "Noto Naskh Arabic", "NotoNaskhArabic", "NotoSansArabic"],
    "sd": ["NotoNastaliqUrdu", "NotoNaskhArabic", "NotoSansArabic"],
    "ar": ["NotoNaskhArabic", "Noto Naskh Arabic", "NotoSansArabic", "NotoNastaliqUrdu"],
    "fa": ["NotoNaskhArabic", "NotoSansArabic", "NotoNastaliqUrdu"],
    "ps": ["NotoNaskhArabic", "NotoSansArabic", "NotoNastaliqUrdu"],
    "ug": ["NotoNaskhArabic", "NotoSansArabic", "NotoNastaliqUrdu"],
    "zh": ["NotoSansCJKsc", "NotoSansCJK", "NotoSansSC"],
    "ja": ["NotoSansCJKsc", "NotoSansCJK", "NotoSansJP"],
    "ko": ["NotoSansCJKsc", "NotoSansCJK", "NotoSansKR"],
}


def _norm(s: str) -> str:
    return s.lower().replace(" ", "").replace("-", "").replace("_", "")


@lru_cache(maxsize=128)
def resolve(lang: str | None = None) -> Path | None:
    """Return the best font file for a language, or None."""
    script = script_for(lang)
    base = (lang or "").split("-")[0].lower()
    families = _LANG_FAMILY_OVERRIDE.get(base) or _SCRIPT_FAMILIES.get(script, _SCRIPT_FAMILIES["latin"])
    idx = _index()

    for fam in families:
        want = _norm(fam)
        # exact stem match first, then startswith, then contains
        for stem, path in idx:
            if stem == want:
                return path
        for stem, path in idx:
            if stem.startswith(want) and "italic" not in stem and "oblique" not in stem:
                return path
        for stem, path in idx:
            if want in stem and "italic" not in stem:
                return path

    # last resort: ask fontconfig
    try:
        r = subprocess.run(["fc-match", "-f", "%{file}", f":lang={lang or 'en'}"] ,
                           capture_output=True, text=True, timeout=5)
        if r.returncode == 0 and r.stdout.strip():
            p = Path(r.stdout.strip())
            if p.is_file():
                return p
    except (OSError, subprocess.SubprocessError):
        pass

    # absolute last resort: any font at all
    return idx[0][1] if idx else None


def fallback() -> Path | None:
    return resolve("en")


def has_shaping() -> bool:
    """True when Pillow can shape complex scripts (libraqm present)."""
    try:
        from PIL import features
        return bool(features.check("raqm"))
    except Exception:
        return False


def load_font(path, size: int, weight: str = "bold"):
    """Load a font at ``size``, applying a variable-font weight when possible."""
    from PIL import ImageFont
    try:
        f = ImageFont.truetype(str(path), size) if path else ImageFont.load_default()
    except Exception:
        return ImageFont.load_default()
    if weight:
        for name in (weight.capitalize(), weight.title(), weight.upper()):
            try:
                f.set_variation_by_name(name)
                break
            except Exception:
                continue
    return f
