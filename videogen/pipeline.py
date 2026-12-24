"""The pipeline: script -> narration -> audio mix -> frames -> MP4."""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import numpy as np

from . import audio as A
from . import fonts as fontlib
from . import script as S
from .encode import VideoPipe, probe_duration
from .render import Renderer, parse_resolution
from .theme import get_palette
from .tts import Speaker, detect_lang

Progress = Callable[[str, float], None]


@dataclass
class Options:
    out: str = "movie.mp4"
    resolution: str = "1080p"
    fps: int = 30
    theme: str | None = None
    lang: str | None = None
    voice: str | None = None
    gender: str = "male"
    rate: str = "+0%"
    pitch: str = "+0Hz"
    backend: str = "auto"
    music: str = "soft"
    music_gain: float = 0.16
    sfx_gain: float = 0.55
    gap: float = 0.55
    quality: str = "balanced"
    seed: int = 7
    style: str = "glow"
    progress_bar: bool = True
    workdir: str | None = None
    target_duration: float | None = None
    keep_temp: bool = False
    title_card: bool = True


@dataclass
class Result:
    path: Path
    duration: float
    scenes: int
    frames: int
    backend: str
    render_seconds: float
    languages: list[str] = field(default_factory=list)


def _noop(msg: str, pct: float) -> None:
    pass


def build(project: S.Project, opts: Options, progress: Progress | None = None) -> Result:
    log = progress or _noop
    t0 = time.time()

    width, height = parse_resolution(opts.resolution)
    theme_name = opts.theme or project.theme
    palette = get_palette(theme_name)
    music_style = opts.music if opts.music != "default" else project.music

    work = Path(opts.workdir or (Path(opts.out).parent / f".{Path(opts.out).stem}_work"))
    work.mkdir(parents=True, exist_ok=True)

    # ---------------------------------------------------------------- 1. voice
    log("Narration ban rahi hai...", 0.02)
    speaker = Speaker(backend=opts.backend, voice=opts.voice or project.voice,
                      gender=opts.gender, rate=opts.rate, pitch=opts.pitch,
                      workdir=work / "voice")

    langs: list[str] = []
    scenes = project.scenes
    for i, sc in enumerate(scenes):
        lang = sc.lang or project.lang or opts.lang or detect_lang(sc.text)
        sc.lang = lang
        if lang not in langs:
            langs.append(lang)
        wav, dur = speaker.say(sc.text, lang=lang, tag=f"s{i}")
        sc.audio_path = str(wav)
        if sc.kind in {"title", "outro"}:
            sc.duration = max(dur + 0.8, sc.hold, 2.4)
        else:
            sc.duration = max(dur + opts.gap, sc.hold, 1.6)
        sc.duration += sc.pause
        log(f"Scene {i + 1}/{len(scenes)} ki awaaz tayyar", 0.02 + 0.23 * (i + 1) / max(1, len(scenes)))

    # optional stretch/compress to hit a target length
    if opts.target_duration:
        natural = sum(s.duration for s in scenes)
        if natural > 0 and abs(natural - opts.target_duration) > 0.5:
            k = opts.target_duration / natural
            k = max(0.6, min(4.0, k))
            for s in scenes:
                s.duration = max(0.8, s.duration * k)
            log(f"Length ko {opts.target_duration:.0f}s par set kiya", 0.25)

    total = sum(s.duration for s in scenes)
    t = 0.0
    for s in scenes:
        s.start = t
        t += s.duration

    # ---------------------------------------------------------------- 2. mix
    log("Sound effects aur music mix ho rahe hain...", 0.27)
    n = int(total * A.SR) + A.SR // 2
    canvas = np.zeros(n, dtype=np.float32)

    for i, sc in enumerate(scenes):
        if sc.audio_path and Path(sc.audio_path).is_file():
            voice, sr = A.read_wav(sc.audio_path)
            if sr != A.SR:
                # cheap linear resample
                idx = np.linspace(0, voice.size - 1, int(voice.size * A.SR / sr))
                voice = np.interp(idx, np.arange(voice.size), voice).astype(np.float32)
            A.place(canvas, voice, sc.start, gain=1.0)

        for j, name in enumerate(sc.sfx):
            clip = A.make_sfx(name, seed=opts.seed + i * 7 + j)
            # land the effect on the start of the scene, or on the last beat
            at = sc.start if j == 0 else sc.start + min(sc.duration * 0.55, 2.0) * j
            A.place(canvas, clip, at, gain=opts.sfx_gain)

    if music_style and music_style != "none":
        bed = A.make_music(total, style=music_style, seed=opts.seed,
                           gain=opts.music_gain)
        A.place(canvas, bed, 0.0, gain=1.0)

    canvas = A.normalize(canvas, 0.94)
    master = work / "master.wav"
    A.write_wav(master, canvas)
    log("Audio mix tayyar", 0.33)

    # ---------------------------------------------------------------- 3. frames
    renderer = Renderer(width, height, opts.fps, palette,
                        style=opts.style, show_progress=opts.progress_bar)
    total_frames = max(1, int(round(total * opts.fps)))
    log(f"{total_frames} frames render ho rahe hain ({width}x{height} @ {opts.fps}fps)...", 0.35)

    visuals = []
    for i, sc in enumerate(scenes):
        label = project.title if sc.kind in {"title", "outro"} else ""
        visuals.append(renderer.prepare(
            sc.text, sc.lang, seed=opts.seed + i * 131,
            kind=sc.kind, label=label))

    out_path = Path(opts.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    with VideoPipe(out_path, width, height, opts.fps,
                   quality=opts.quality, audio=master) as pipe:
        idx = 0
        for si, sc in enumerate(scenes):
            vis = visuals[si]
            fcount = max(1, int(round(sc.duration * opts.fps)))
            for f in range(fcount):
                local_t = f / opts.fps
                pct = idx / total_frames
                pipe.write(renderer.frame(vis, local_t, sc.duration, pct))
                idx += 1
                if idx % max(1, opts.fps * 2) == 0:
                    done = 0.35 + 0.60 * (idx / total_frames)
                    log(f"Frame {idx}/{total_frames}", done)

    log("Video file likhi ja rahi hai...", 0.97)
    real = probe_duration(out_path) or total

    if not opts.keep_temp:
        import shutil
        shutil.rmtree(work, ignore_errors=True)

    return Result(path=out_path, duration=real, scenes=len(scenes),
                  frames=idx, backend=speaker.backend,
                  render_seconds=time.time() - t0, languages=langs)


def estimate(project: S.Project, opts: Options) -> dict:
    """Rough cost/length estimate before rendering."""
    langs = []
    for sc in project.scenes:
        lg = sc.lang or project.lang or opts.lang or detect_lang(sc.text)
        if lg not in langs:
            langs.append(lg)
    words = sum(len(s.text.split()) for s in project.scenes)
    # ~2.6 words per second for narration, plus gaps
    est = words / 2.6 + sum(max(0.0, s.pause) for s in project.scenes) + \
        opts.gap * len(project.scenes)
    w, h = parse_resolution(opts.resolution)
    frames = int(est * opts.fps)
    return {
        "scenes": len(project.scenes),
        "words": words,
        "languages": langs,
        "estimated_seconds": round(est, 1),
        "resolution": f"{w}x{h}",
        "fps": opts.fps,
        "frames": frames,
        "shaping": "harfbuzz" if fontlib.has_shaping() else "basic",
        "font_ok": bool(fontlib.resolve(langs[0] if langs else "en")),
    }
