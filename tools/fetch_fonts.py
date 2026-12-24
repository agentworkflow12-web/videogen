#!/usr/bin/env python3
"""Download the Noto fonts the renderer needs into assets/fonts/.

Run once before packaging (the GitHub Actions build does this automatically).
Everything here is SIL Open Font License, so it can ship inside the exe.
"""
from __future__ import annotations

import sys
import urllib.request
from pathlib import Path

BASE = "https://github.com/google/fonts/raw/main/ofl"

FONTS = {
    # local name                       -> upstream path
    "NotoSans.ttf":                     f"{BASE}/notosans/NotoSans%5Bwdth,wght%5D.ttf",
    "NotoNastaliqUrdu.ttf":             f"{BASE}/notonastaliqurdu/NotoNastaliqUrdu%5Bwght%5D.ttf",
    "NotoNaskhArabic.ttf":              f"{BASE}/notonaskharabic/NotoNaskhArabic%5Bwght%5D.ttf",
    "NotoSansArabic.ttf":               f"{BASE}/notosansarabic/NotoSansArabic%5Bwdth,wght%5D.ttf",
    "NotoSansDevanagari.ttf":           f"{BASE}/notosansdevanagari/NotoSansDevanagari%5Bwdth,wght%5D.ttf",
    "NotoSansBengali.ttf":              f"{BASE}/notosansbengali/NotoSansBengali%5Bwdth,wght%5D.ttf",
    "NotoSansGurmukhi.ttf":             f"{BASE}/notosansgurmukhi/NotoSansGurmukhi%5Bwdth,wght%5D.ttf",
    "NotoSansGujarati.ttf":             f"{BASE}/notosansgujarati/NotoSansGujarati%5Bwdth,wght%5D.ttf",
    "NotoSansTamil.ttf":                f"{BASE}/notosanstamil/NotoSansTamil%5Bwdth,wght%5D.ttf",
    "NotoSansTelugu.ttf":               f"{BASE}/notosanstelugu/NotoSansTelugu%5Bwdth,wght%5D.ttf",
    "NotoSansKannada.ttf":              f"{BASE}/notosanskannada/NotoSansKannada%5Bwdth,wght%5D.ttf",
    "NotoSansMalayalam.ttf":            f"{BASE}/notosansmalayalam/NotoSansMalayalam%5Bwdth,wght%5D.ttf",
    "NotoSansSinhala.ttf":              f"{BASE}/notosanssinhala/NotoSansSinhala%5Bwdth,wght%5D.ttf",
    "NotoSansThai.ttf":                 f"{BASE}/notosansthai/NotoSansThai%5Bwdth,wght%5D.ttf",
    "NotoSansHebrew.ttf":               f"{BASE}/notosanshebrew/NotoSansHebrew%5Bwdth,wght%5D.ttf",
    "NotoSansEthiopic.ttf":             f"{BASE}/notosansethiopic/NotoSansEthiopic%5Bwdth,wght%5D.ttf",
    "NotoSansGeorgian.ttf":             f"{BASE}/notosansgeorgian/NotoSansGeorgian%5Bwdth,wght%5D.ttf",
    "NotoSansArmenian.ttf":             f"{BASE}/notosansarmenian/NotoSansArmenian%5Bwdth,wght%5D.ttf",
}

CJK = {
    "NotoSansCJKsc.otf":
        "https://github.com/notofonts/noto-cjk/raw/main/Sans/OTF/SimplifiedChinese/NotoSansCJKsc-Regular.otf",
}


def grab(name: str, url: str, dest: Path) -> bool:
    out = dest / name
    if out.exists() and out.stat().st_size > 20_000:
        print(f"  = {name} (already there)")
        return True
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "videogen-fontfetch"})
        with urllib.request.urlopen(req, timeout=120) as r:
            data = r.read()
        if len(data) < 20_000:
            raise ValueError("file too small")
        out.write_bytes(data)
        print(f"  + {name}  ({len(data) / 1024:.0f} KB)")
        return True
    except Exception as exc:
        print(f"  ! {name} failed: {exc}")
        return False


def main(argv: list[str]) -> int:
    dest = Path(__file__).resolve().parent.parent / "assets" / "fonts"
    dest.mkdir(parents=True, exist_ok=True)
    print(f"Downloading Noto fonts into {dest}")
    ok = sum(grab(n, u, dest) for n, u in FONTS.items())
    if "--cjk" in argv or "--all" in argv:
        ok += sum(grab(n, u, dest) for n, u in CJK.items())
    print(f"\n{ok} font(s) ready.")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
