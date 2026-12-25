"""Command line interface."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from . import audio as A
from . import fonts as fontlib
from . import script as S
from .encode import ffmpeg_exe, ffmpeg_version
from .pipeline import Options, build, estimate
from .render import RESOLUTIONS
from .theme import list_palettes
from .tts import Speaker, describe_backend, detect_lang, sapi_voices

BANNER = r"""
 __   __ _     _        ___              
 \ \ / /(_) __| | ___  / _ \ ___ _ __    
  \ V / | |/ _` |/ _ \| | | / _ \ '_ \   
   | |  | | (_| |  __/| |_| |  __/ | | |  
   |_|  |_|\__,_|\___| \___/ \___|_| |_|  
 script -> HD video, offline, no API keys
"""


def _safe_stdio() -> None:
    """Windows consoles default to cp1252, which cannot encode Urdu or box
    glyphs.  Without this, printing a title or a progress bar raises
    UnicodeEncodeError and kills the run."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def _safe(text: str) -> str:
    """Printable on any console encoding."""
    return str(text).encode("ascii", "replace").decode("ascii")


def _bar(msg: str, pct: float) -> None:
    pct = max(0.0, min(1.0, pct))
    width = 28
    filled = int(width * pct)
    bar = "#" * filled + "-" * (width - filled)
    msg = msg.encode("ascii", "replace").decode("ascii")
    try:
        sys.stdout.write(f"\r  [{bar}] {pct * 100:5.1f}%  {msg[:52]:<52}")
        sys.stdout.flush()
        if pct >= 0.999:
            sys.stdout.write("\n")
    except UnicodeEncodeError:
        pass


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="videogen",
        description="Script se HD video banayein: narration, sound effects aur music ke saath. "
                    "Koi API key nahi chahiye.")
    p.add_argument("--version", action="version", version=f"videogen {__version__}")

    sub = p.add_subparsers(dest="cmd")

    b = sub.add_parser("build", help="script se video banayein")
    b.add_argument("script", help="script file (.txt ya .json)")
    b.add_argument("-o", "--out", default="movie.mp4", help="output file (default movie.mp4)")
    b.add_argument("--lang", default=None, help="zuban, e.g. ur, hi, en, ar (auto-detect default)")
    b.add_argument("--voice", default=None, help="specific voice name")
    b.add_argument("--gender", default="male", choices=["male", "female"])
    b.add_argument("--rate", default="+0%", help="bolne ki raftaar, e.g. +10%%")
    b.add_argument("--pitch", default="+0Hz", help="awaaz ka pitch, e.g. +20Hz")
    b.add_argument("--backend", default="auto",
                   choices=["auto", "edge", "sapi", "espeak", "silent"])
    b.add_argument("--resolution", default="1080p",
                   help="720p | 1080p | 1440p | 4k | vertical | square | 1920x1080")
    b.add_argument("--fps", type=int, default=30)
    b.add_argument("--theme", default=None, help=" | ".join(list_palettes()))
    b.add_argument("--style", default="glow", choices=["glow", "calm"])
    b.add_argument("--music", default="soft", choices=A.music_styles())
    b.add_argument("--music-gain", type=float, default=0.16)
    b.add_argument("--sfx-gain", type=float, default=0.55)
    b.add_argument("--gap", type=float, default=0.55, help="scenes ke darmiyan khamoshi (sec)")
    b.add_argument("--duration", type=float, default=None,
                   help="target length seconds mein (e.g. 60 ya 600)")
    b.add_argument("--quality", default="balanced", choices=["fast", "balanced", "high"])
    b.add_argument("--seed", type=int, default=7)
    b.add_argument("--no-progress-bar", action="store_true")
    b.add_argument("--keep-temp", action="store_true")
    b.add_argument("--quiet", action="store_true")

    sub.add_parser("voices", help="available voices dekhein")
    sub.add_parser("themes", help="themes ki list")
    sub.add_parser("sfx", help="sound effects ki list")
    sub.add_parser("doctor", help="system check")
    sub.add_parser("gui", help="graphical window kholein")

    e = sub.add_parser("estimate", help="render se pehle andaza lagayein")
    e.add_argument("script")
    e.add_argument("--lang", default=None)
    e.add_argument("--resolution", default="1080p")
    e.add_argument("--fps", type=int, default=30)
    e.add_argument("--gap", type=float, default=0.55)
    return p


KNOWN = {"build", "voices", "themes", "sfx", "doctor", "gui", "estimate"}


def _cmd_build(args) -> int:
    if not args.quiet:
        print(BANNER)
    try:
        proj = S.load(args.script, default_lang=args.lang)
    except (OSError, S.ScriptError, ValueError) as exc:
        print(f"  Script padhne mein masla: {exc}", file=sys.stderr)
        return 2

    opts = Options(
        out=args.out, resolution=args.resolution, fps=args.fps,
        theme=args.theme, lang=args.lang, voice=args.voice, gender=args.gender,
        rate=args.rate, pitch=args.pitch, backend=args.backend,
        music=args.music, music_gain=args.music_gain, sfx_gain=args.sfx_gain,
        gap=args.gap, quality=args.quality, seed=args.seed, style=args.style,
        progress_bar=not args.no_progress_bar, target_duration=args.duration,
        keep_temp=args.keep_temp,
    )

    print(f"  Title    : {_safe(proj.title)}")
    print(f"  Scenes   : {len(proj.scenes)}")
    print(f"  Output   : {args.out}")
    print(f"  Backend  : {args.backend}")
    print()

    try:
        res = build(proj, opts, progress=None if args.quiet else _bar)
    except KeyboardInterrupt:
        print("\n  Cancel kar diya.")
        return 130
    except Exception as exc:
        print(f"\n  Fail: {exc}", file=sys.stderr)
        return 1

    mb = res.path.stat().st_size / (1024 * 1024) if res.path.exists() else 0
    mins, secs = divmod(int(res.duration), 60)
    print()
    print(f"  OK  Tayyar: {res.path}")
    print(f"    Length : {mins}m {secs}s")
    print(f"    Scenes : {res.scenes}   Frames: {res.frames}")
    print(f"    Voice  : {res.backend}   Zuban: {', '.join(res.languages)}")
    print(f"    Size   : {mb:.1f} MB   Render: {res.render_seconds:.1f}s")
    return 0


def _cmd_voices(args) -> int:
    sp = Speaker(backend="auto")
    print(f"  Backend: {sp.backend} - {describe_backend(sp.backend)}\n")
    try:
        import asyncio
        from .tts import list_edge_voices
        voices = asyncio.run(list_edge_voices())
    except Exception as exc:
        print(f"  Edge voices list nahi mil saki ({exc}).")
        voices = []
    if voices:
        by_locale: dict[str, list[str]] = {}
        for v in voices:
            by_locale.setdefault(v["Locale"], []).append(v["ShortName"])
        print(f"  {len(voices)} neural voices, {len(by_locale)} locales:\n")
        for loc in sorted(by_locale):
            print(f"    {loc:<10} {', '.join(by_locale[loc])}")
    sv = sapi_voices()
    if sv:
        print("\n  Windows SAPI voices (offline):")
        for v in sv:
            print(f"    {v}")
    return 0


def _cmd_themes(args) -> int:
    print("  Themes:")
    for t in list_palettes():
        print(f"    {t}")
    print("\n  Music styles:")
    for m in A.music_styles():
        print(f"    {m}")
    return 0


def _cmd_sfx(args) -> int:
    print("  Sound effects (script mein [sfx: name] likhein):")
    for s in A.sfx_names():
        print(f"    {s}")
    return 0


def _cmd_doctor(args) -> int:
    print("  System check\n")
    ok = True
    print(f"  Python        : {sys.version.split()[0]}")
    print(f"  Platform      : {sys.platform}")
    try:
        print(f"  ffmpeg        : {ffmpeg_version()}")
        print(f"  ffmpeg path   : {ffmpeg_exe()}")
    except Exception as exc:
        print(f"  ffmpeg        : MISSING ({exc})")
        ok = False
    print(f"  Text shaping  : {'harfbuzz (behtareen)' if fontlib.has_shaping() else 'basic fallback'}")
    for lang in ("en", "ur", "hi", "zh"):
        f = fontlib.resolve(lang)
        print(f"  Font {lang:<9}: {f.name if f else 'MISSING'}")
        if not f:
            ok = False
    sp = Speaker(backend="auto")
    print(f"  TTS backend   : {sp.backend} - {describe_backend(sp.backend)}")
    if sp.backend == "silent":
        ok = False
    print(f"\n  {'Sab theek hai.' if ok else 'Kuch cheezein missing hain, upar dekhein.'}")
    return 0 if ok else 1


def _cmd_estimate(args) -> int:
    proj = S.load(args.script, default_lang=args.lang)
    opts = Options(resolution=args.resolution, fps=args.fps, gap=args.gap, lang=args.lang)
    print(json.dumps(estimate(proj, opts), ensure_ascii=False, indent=2))
    return 0


def _cmd_gui(args) -> int:
    try:
        from .gui import main as gui_main
    except Exception as exc:
        print(f"  GUI nahi khul saka: {exc}", file=sys.stderr)
        return 1
    gui_main()
    return 0


def main(argv: list[str] | None = None) -> int:
    _safe_stdio()
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        argv = ["gui"]
    if argv[0] not in KNOWN and not argv[0].startswith("-"):
        argv = ["build"] + argv

    parser = _build_parser()
    args = parser.parse_args(argv)
    cmd = args.cmd or "build"
    return {
        "build": _cmd_build, "voices": _cmd_voices, "themes": _cmd_themes,
        "sfx": _cmd_sfx, "doctor": _cmd_doctor, "gui": _cmd_gui,
        "estimate": _cmd_estimate,
    }[cmd](args)


if __name__ == "__main__":
    raise SystemExit(main())
