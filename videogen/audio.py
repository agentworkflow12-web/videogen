"""Procedural sound effects and music.

Nothing here downloads a sample pack.  Every sound is synthesised with numpy,
so the app stays self contained and free of licensing problems.
"""
from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

SR = 24000


# ---------------------------------------------------------------------------
# small DSP helpers
# ---------------------------------------------------------------------------
def _env(n: int, attack: float, decay: float, power: float = 2.0) -> np.ndarray:
    a = max(1, int(attack * SR))
    d = max(1, int(decay * SR))
    e = np.ones(n, dtype=np.float32)
    a = min(a, n)
    e[:a] = np.linspace(0.0, 1.0, a, dtype=np.float32) ** (1.0 / max(power, 0.1))
    tail = min(d, n - a)
    if tail > 0:
        e[n - tail:] = (np.linspace(1.0, 0.0, tail, dtype=np.float32) ** power)
    return e


def _noise(n: int, rng: np.random.Generator) -> np.ndarray:
    return rng.standard_normal(n).astype(np.float32) * 0.5


def _lowpass(x: np.ndarray, cutoff: float) -> np.ndarray:
    """One-pole low pass; cheap and stable."""
    if cutoff >= SR / 2:
        return x
    a = np.exp(-2.0 * np.pi * cutoff / SR)
    y = np.empty_like(x)
    acc = 0.0
    for i in range(x.size):          # vectorised alternative is slower here
        acc = (1 - a) * x[i] + a * acc
        y[i] = acc
    return y


def _lowpass_fast(x: np.ndarray, cutoff: float) -> np.ndarray:
    """FFT brick-wall-ish low pass, much faster for long buffers."""
    if cutoff >= SR / 2 or x.size < 64:
        return x
    spec = np.fft.rfft(x)
    freqs = np.fft.rfftfreq(x.size, 1 / SR)
    spec *= 1.0 / (1.0 + (freqs / max(cutoff, 1.0)) ** 4)
    return np.fft.irfft(spec, n=x.size).astype(np.float32)


def _bandpass(x: np.ndarray, lo: float, hi: float) -> np.ndarray:
    """Keep only the band between ``lo`` and ``hi`` Hz."""
    return _lowpass_fast(x, hi) - _lowpass_fast(x, lo)


def _tone(freq: float, n: int, kind: str = "sine") -> np.ndarray:
    t = np.arange(n, dtype=np.float32) / SR
    ph = 2 * np.pi * freq * t
    if kind == "sine":
        return np.sin(ph).astype(np.float32)
    if kind == "tri":
        return (2 / np.pi * np.arcsin(np.sin(ph))).astype(np.float32)
    if kind == "saw":
        return (2 * (t * freq - np.floor(0.5 + t * freq))).astype(np.float32)
    if kind == "square":
        return np.sign(np.sin(ph)).astype(np.float32)
    return np.sin(ph).astype(np.float32)


def _norm(x: np.ndarray, peak: float = 0.9) -> np.ndarray:
    m = float(np.max(np.abs(x))) if x.size else 0.0
    return x if m < 1e-9 else (x / m * peak).astype(np.float32)


# ---------------------------------------------------------------------------
# effects
# ---------------------------------------------------------------------------
def sfx_whoosh(dur: float = 0.85, seed: int = 1) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = int(dur * SR)
    noise = _noise(n, rng)
    sweep = np.linspace(0.6, 5.0, n, dtype=np.float32) ** 2
    out = np.zeros(n, dtype=np.float32)
    step = 512
    for i in range(0, n, step):
        seg = noise[i:i + step]
        out[i:i + step] = _lowpass_fast(seg, 400 * float(sweep[i]))
    return _norm(out * _env(n, 0.25, 0.45), 0.55)


def sfx_impact(dur: float = 1.1, seed: int = 2) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float32) / SR
    body = np.sin(2 * np.pi * (90 * np.exp(-t * 3)) * t) * np.exp(-t * 6)
    crack = _lowpass_fast(_noise(n, rng), 6000) * np.exp(-t * 40)
    return _norm(body * 1.2 + crack * 0.7, 0.75)


def sfx_chime(dur: float = 1.6, seed: int = 3) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = int(dur * SR)
    base = 880.0
    out = np.zeros(n, dtype=np.float32)
    for k, amp in ((1, 1.0), (2, 0.45), (3, 0.22), (4.7, 0.12)):
        out += _tone(base * k, n) * amp * np.exp(-np.arange(n) / (SR * (0.55 / k)))
    return _norm(out * _env(n, 0.005, 0.9), 0.45)


def sfx_pop(dur: float = 0.28, seed: int = 4) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float32) / SR
    f = 700 * np.exp(-t * 18) + 160
    out = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 22)
    return _norm(out, 0.4)


def sfx_riser(dur: float = 2.4, seed: int = 5) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float32) / SR
    sweep = 200 * np.exp(t * 1.6)
    tone = np.sin(2 * np.pi * np.cumsum(sweep) / SR) * 0.5
    air = _lowpass_fast(_noise(n, rng), 3000) * 0.35
    amp = (t / dur) ** 1.8
    return _norm((tone + air) * amp, 0.5)


def sfx_heartbeat(dur: float = 1.4, seed: int = 6) -> np.ndarray:
    n = int(dur * SR)
    out = np.zeros(n, dtype=np.float32)
    for start, gain in ((0.0, 1.0), (0.34, 0.7)):
        s = int(start * SR)
        seg = min(int(0.3 * SR), n - s)
        if seg <= 0:
            continue
        t = np.arange(seg, dtype=np.float32) / SR
        out[s:s + seg] += np.sin(2 * np.pi * 58 * t) * np.exp(-t * 14) * gain
    return _norm(out, 0.6)


def sfx_type(dur: float = 0.9, seed: int = 7) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = int(dur * SR)
    out = np.zeros(n, dtype=np.float32)
    pos = 0
    while pos < n - 400:
        L = 260
        seg = _lowpass_fast(_noise(L, rng), 5000) * np.exp(-np.arange(L) / 60.0)
        out[pos:pos + L] += seg * 0.5
        pos += int(SR * 0.085) + int(rng.integers(0, 40))
    return _norm(out, 0.35)


def sfx_wind(dur: float = 4.0, seed: int = 8) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = int(dur * SR)
    base = _lowpass_fast(_noise(n, rng), 700)
    lfo = 0.65 + 0.35 * np.sin(2 * np.pi * 0.12 * np.arange(n) / SR)
    return _norm(base * lfo * _env(n, 0.6, 0.9), 0.35)


SFX = {
    "whoosh": sfx_whoosh, "impact": sfx_impact, "chime": sfx_chime,
    "pop": sfx_pop, "riser": sfx_riser, "heartbeat": sfx_heartbeat,
    "type": sfx_type, "wind": sfx_wind,
}


def make_sfx(name: str, seed: int = 0) -> np.ndarray:
    fn = SFX.get((name or "").strip().lower())
    if fn is None:
        return np.zeros(int(0.2 * SR), dtype=np.float32)
    return fn(seed=seed or 1)


def sfx_names() -> list[str]:
    return sorted(SFX)


# ---------------------------------------------------------------------------
# music beds
# ---------------------------------------------------------------------------
_PROGRESSIONS = {
    "soft": [(0, 4, 7), (5, 9, 12), (-3, 0, 4), (-5, -1, 2)],
    "epic": [(0, 4, 7), (-2, 2, 5), (3, 7, 10), (-4, 0, 3)],
    "sad": [(0, 3, 7), (-4, 0, 3), (-2, 2, 5), (-5, -1, 2)],
    "upbeat": [(0, 4, 7), (7, 11, 14), (5, 9, 12), (-3, 0, 4)],
    "none": [],
}


def make_music(duration: float, style: str = "soft", root: float = 220.0,
               seed: int = 11, gain: float = 1.0) -> np.ndarray:
    """A slow evolving chord pad, deterministic for a given seed."""
    n = max(1, int(duration * SR))
    if style not in _PROGRESSIONS or style == "none":
        return np.zeros(n, dtype=np.float32)

    rng = np.random.default_rng(seed)
    out = np.zeros(n, dtype=np.float32)
    chords = _PROGRESSIONS[style]
    bar = max(2.0, 3.2 if style == "soft" else 2.4)
    bars = int(np.ceil(duration / bar))

    def hz(semis: float) -> float:
        return root * (2 ** (semis / 12.0))

    for b in range(bars):
        s = int(b * bar * SR)
        if s >= n:
            break
        e = min(n, s + int(bar * SR) + int(1.2 * SR))
        L = e - s
        chord = chords[b % len(chords)]
        t = np.arange(L, dtype=np.float32) / SR
        seg = np.zeros(L, dtype=np.float32)
        for i, semi in enumerate(chord):
            f = hz(semi)
            for det in (-0.4, 0.4):
                seg += _tone(f * (1 + det / 100), L, "tri") * (0.28 / (i + 1))
            seg += _tone(f * 2, L, "sine") * 0.06
        # gentle tremolo + soft edges so bars blend
        seg *= 0.9 + 0.1 * np.sin(2 * np.pi * 0.18 * t + rng.uniform(0, 6))
        seg *= _env(L, 0.8, 1.1, power=1.4)
        out[s:e] += seg[:L]

    out = _lowpass_fast(out, 2200)
    out = _norm(out, 0.55) * gain
    # fade the whole bed in/out
    fade = int(min(2.0, duration / 6) * SR)
    if fade > 1:
        out[:fade] *= np.linspace(0, 1, fade, dtype=np.float32)
        out[-fade:] *= np.linspace(1, 0, fade, dtype=np.float32)
    return out


def music_styles() -> list[str]:
    return sorted(_PROGRESSIONS)


# ---------------------------------------------------------------------------
# WAV IO
# ---------------------------------------------------------------------------
def write_wav(path: str | Path, samples: np.ndarray, sr: int = SR) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    x = np.clip(samples, -1.0, 1.0)
    pcm = (x * 32767.0).astype("<i2")
    with wave.open(str(p), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())
    return p


def read_wav(path: str | Path) -> tuple[np.ndarray, int]:
    with wave.open(str(path), "rb") as w:
        ch, sw, sr = w.getnchannels(), w.getsampwidth(), w.getframerate()
        raw = w.readframes(w.getnframes())
    if sw == 2:
        x = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    elif sw == 1:
        x = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128) / 128.0
    else:
        x = np.frombuffer(raw, dtype="<i4").astype(np.float32) / 2147483648.0
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    return x, sr


def place(canvas: np.ndarray, clip: np.ndarray, at_sec: float, sr: int = SR,
          gain: float = 1.0) -> None:
    """Mix ``clip`` into ``canvas`` starting at ``at_sec`` (in place)."""
    s = int(at_sec * sr)
    if s >= canvas.size:
        return
    if s < 0:
        clip = clip[-s:]
        s = 0
    e = min(canvas.size, s + clip.size)
    if e <= s:
        return
    canvas[s:e] += clip[:e - s] * gain


def normalize(canvas: np.ndarray, target: float = 0.94) -> np.ndarray:
    m = float(np.max(np.abs(canvas))) if canvas.size else 0.0
    if m > target and m > 1e-9:
        canvas = canvas * (target / m)
    return canvas
