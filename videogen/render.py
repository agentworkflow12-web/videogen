"""Frame renderer: procedural backgrounds + shaped multilingual typography."""
from __future__ import annotations

import math
import random
import textwrap
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from . import fonts as fontlib
from .theme import Palette, get_palette

RESOLUTIONS = {
    "720p": (1280, 720),
    "1080p": (1920, 1080),
    "1440p": (2560, 1440),
    "4k": (3840, 2160),
    "vertical": (1080, 1920),
    "square": (1080, 1080),
}

MAX_TEXT_WIDTH_RATIO = 0.80
BG_ZOOM = 1.22          # background is rendered larger so it can pan


# ---------------------------------------------------------------------------
# text shaping
# ---------------------------------------------------------------------------
_HAS_RAQM = fontlib.has_shaping()


def _shape(text: str, lang: str | None) -> str:
    """Pre-shape complex scripts when Pillow lacks libraqm."""
    if _HAS_RAQM or not fontlib.is_rtl(lang):
        return text
    try:
        import arabic_reshaper
        from bidi.algorithm import get_display
        return get_display(arabic_reshaper.reshape(text))
    except Exception:
        return text


def _draw_kwargs(lang: str | None) -> dict:
    if _HAS_RAQM and fontlib.is_rtl(lang):
        return {"direction": "rtl", "language": (lang or "ur").split("-")[0]}
    if _HAS_RAQM:
        return {"direction": "ltr"}
    return {}


@dataclass
class Fitted:
    lines: list[str]
    font: ImageFont.FreeTypeFont
    size: int
    line_height: int


def fit_text(text: str, lang: str | None, box_w: int, box_h: int,
             max_size: int, min_size: int = 18, weight_lines: int = 6) -> Fitted:
    """Pick the biggest font size at which ``text`` fits the box."""
    path = fontlib.resolve(lang) or fontlib.fallback()
    probe = Image.new("RGB", (10, 10))
    pd = ImageDraw.Draw(probe)
    shaped_full = _shape(text, lang)
    kw = _draw_kwargs(lang)

    size = max_size
    while size >= min_size:
        font = fontlib.load_font(path, size)
        try:
            words = shaped_full.split()
            lines: list[str] = []
            cur = ""
            for w in words:
                trial = (cur + " " + w).strip()
                if not cur or pd.textlength(trial, font=font, **kw) <= box_w:
                    cur = trial
                else:
                    lines.append(cur)
                    cur = w
            if cur:
                lines.append(cur)
        except Exception:
            lines = textwrap.wrap(shaped_full, width=max(8, int(box_w / (size * 0.55))))

        lh = int(size * 1.38)
        fits = (len(lines) <= weight_lines and
                all(pd.textlength(l, font=font, **kw) <= box_w for l in lines) and
                len(lines) * lh <= box_h)
        if fits:
            return Fitted(lines, font, size, lh)
        size -= max(2, size // 18)

    font = fontlib.load_font(path, min_size)
    return Fitted([shaped_full], font, min_size, int(min_size * 1.38))


# ---------------------------------------------------------------------------
# background generation
# ---------------------------------------------------------------------------
def _radial(w: int, h: int, cx: float, cy: float, r: float) -> np.ndarray:
    yy, xx = np.ogrid[0:h, 0:w]
    d2 = ((xx - cx) ** 2 + (yy - cy) ** 2).astype(np.float32)
    return np.exp(-d2 / (2.0 * max(r, 1.0) ** 2))


def build_background(w: int, h: int, palette: Palette, seed: int,
                     style: str = "glow") -> Image.Image:
    """A soft gradient with drifting light blobs, baked at BG_ZOOM scale."""
    rng = np.random.default_rng(seed)
    W, H = int(w * BG_ZOOM), int(h * BG_ZOOM)

    top = np.array(palette.top, dtype=np.float32)
    bot = np.array(palette.bottom, dtype=np.float32)
    ramp = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None, None]
    img = top[None, None, :] * (1 - ramp) + bot[None, None, :] * ramp
    img = np.repeat(img, W, axis=1)

    a1 = np.array(palette.accent, dtype=np.float32)
    a2 = np.array(palette.accent2, dtype=np.float32)

    n_blobs = 3 if style == "calm" else 5
    for i in range(n_blobs):
        cx = rng.uniform(0.05, 0.95) * W
        cy = rng.uniform(0.05, 0.95) * H
        r = rng.uniform(0.18, 0.42) * max(W, H)
        col = a1 if i % 2 == 0 else a2
        strength = rng.uniform(0.16, 0.34)
        img += _radial(W, H, cx, cy, r)[:, :, None] * col[None, None, :] * strength

    # a soft diagonal light band
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    ang = rng.uniform(-0.6, 0.6)
    band = np.exp(-(((xx * math.sin(ang) - yy * math.cos(ang)) / (0.32 * W)) ** 2))
    img += band[:, :, None] * a1[None, None, :] * 0.07

    # vignette
    vy, vx = np.ogrid[0:H, 0:W]
    nd = (((vx - W / 2) / (W / 2)) ** 2 + ((vy - H / 2) / (H / 2)) ** 2).astype(np.float32)
    img *= np.clip(1.06 - 0.30 * nd, 0.35, 1.0)[:, :, None]

    # fine grain for texture
    gh, gw = H // 2 + 1, W // 2 + 1
    grain = rng.normal(0, 3.0, (gh, gw)).astype(np.float32)
    grain = np.repeat(np.repeat(grain, 2, axis=0), 2, axis=1)[:H, :W, None]
    img = img + grain

    img = np.clip(img, 0, 255).astype(np.uint8)
    return Image.fromarray(img, "RGB").filter(ImageFilter.GaussianBlur(radius=max(1, W // 500)))


# ---------------------------------------------------------------------------
# scene visual
# ---------------------------------------------------------------------------
@dataclass
class SceneVisual:
    bg: Image.Image
    overlay: Image.Image          # RGBA, static text + chrome
    progress_base: Image.Image    # RGBA track for the progress bar
    seed: int
    pan_dx: float = 0.0
    pan_dy: float = 0.0
    zoom: float = 0.06


class Renderer:
    def __init__(self, width: int = 1920, height: int = 1080, fps: int = 30,
                 palette: Palette | None = None, style: str = "glow",
                 show_progress: bool = True):
        self.w, self.h, self.fps = width, height, fps
        self.palette = palette or get_palette(None)
        self.style = style
        self.show_progress = show_progress

    # -- helpers ---------------------------------------------------------
    def _box(self) -> tuple[int, int, int, int]:
        mw = int(self.w * MAX_TEXT_WIDTH_RATIO)
        mh = int(self.h * 0.62)
        x0 = (self.w - mw) // 2
        y0 = (self.h - mh) // 2
        return x0, y0, x0 + mw, y0 + mh

    def _corner_label(self, text: str, lang: str | None) -> Image.Image:
        layer = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        if not text:
            return layer
        d = ImageDraw.Draw(layer)
        path = fontlib.resolve("en") or fontlib.fallback()
        size = max(14, self.w // 78)
        font = fontlib.load_font(path, size, weight="medium")
        pad = int(self.w * 0.032)
        d.text((pad, pad), _shape(text, lang), font=font,
               fill=(*self.palette.subtext, 150), **_draw_kwargs(lang))
        return layer

    # -- scene prep ------------------------------------------------------
    def prepare(self, text: str, lang: str | None, seed: int, *,
                kind: str = "scene", label: str = "") -> SceneVisual:
        pal = self.palette
        bg = build_background(self.w, self.h, pal, seed, self.style)

        layer = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        x0, y0, x1, y1 = self._box()
        box_w, box_h = x1 - x0, y1 - y0

        is_card = kind in {"title", "outro"}
        max_size = int(self.w * (0.085 if is_card else 0.062))
        fitted = fit_text(text, lang, box_w, box_h, max_size=max_size,
                          min_size=max(16, self.w // 90),
                          weight_lines=4 if is_card else 6)

        total_h = len(fitted.lines) * fitted.line_height
        ty = (self.h - total_h) / 2
        kw = _draw_kwargs(lang)

        # Nastaliq and Devanagari sit far below their nominal line box, so we
        # centre on the real ink instead of the layout rectangle.
        probe = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
        placed: list[tuple[str, float, float]] = []
        for i, line in enumerate(fitted.lines):
            lw = probe.textlength(line, font=fitted.font, **kw)
            placed.append((line, (self.w - lw) / 2, ty + i * fitted.line_height))
        try:
            boxes = [probe.textbbox((lx, ly), ln, font=fitted.font, **kw)
                     for ln, lx, ly in placed]
            ink_top = min(b[1] for b in boxes)
            ink_bot = max(b[3] for b in boxes)
            shift = self.h / 2 - (ink_top + ink_bot) / 2
        except Exception:
            ink_bot, shift = ty + total_h, 0.0
        placed = [(ln, lx, ly + shift) for ln, lx, ly in placed]

        # soft shadow behind the text so it reads on any background
        shadow = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        sd = ImageDraw.Draw(shadow)
        for line, lx, ly in placed:
            for ox, oy in ((3, 4), (-3, 4), (3, -4)):
                sd.text((lx + ox, ly + oy), line, font=fitted.font,
                        fill=(0, 0, 0, 170), **kw)
        shadow = shadow.filter(ImageFilter.GaussianBlur(radius=max(2, self.w // 480)))
        layer = Image.alpha_composite(layer, shadow)

        d = ImageDraw.Draw(layer)
        for line, lx, ly in placed:
            d.text((lx, ly), line, font=fitted.font, fill=(*pal.text, 255), **kw)

        if is_card:
            # accent rule under the card text
            rule_w = int(self.w * 0.18)
            ry = ink_bot + shift + int(self.h * 0.022)
            d.rounded_rectangle(
                [self.w // 2 - rule_w // 2, ry, self.w // 2 + rule_w // 2, ry + max(3, self.h // 260)],
                radius=max(2, self.h // 400), fill=(*pal.accent, 235))

        layer = Image.alpha_composite(layer, self._corner_label(label, lang))

        # progress bar track
        track = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        if self.show_progress:
            td = ImageDraw.Draw(track)
            bar_h = max(3, self.h // 240)
            pad = int(self.w * 0.04)
            y = self.h - pad
            td.rounded_rectangle([pad, y, self.w - pad, y + bar_h],
                                 radius=bar_h // 2, fill=(255, 255, 255, 42))

        rng = random.Random(seed)
        return SceneVisual(
            bg=bg, overlay=layer, progress_base=track, seed=seed,
            pan_dx=rng.uniform(-1, 1), pan_dy=rng.uniform(-1, 1),
            zoom=rng.uniform(0.05, 0.10),
        )

    # -- per frame -------------------------------------------------------
    def frame(self, vis: SceneVisual, local_t: float, dur: float,
              global_pct: float) -> bytes:
        """Return one raw RGB24 frame."""
        dur = max(dur, 1e-3)
        p = min(1.0, max(0.0, local_t / dur))

        # ken burns: crop a moving window out of the oversized background
        bw, bh = vis.bg.size
        z = vis.zoom * p
        cw, ch = bw / (1.0 + z), bh / (1.0 + z)
        max_ox, max_oy = bw - cw, bh - ch
        ox = (0.5 + 0.5 * vis.pan_dx * (2 * p - 1)) * max_ox
        oy = (0.5 + 0.5 * vis.pan_dy * (2 * p - 1)) * max_oy
        ox = min(max(ox, 0), max_ox)
        oy = min(max(oy, 0), max_oy)
        base = vis.bg.crop((int(ox), int(oy), int(ox + cw), int(oy + ch)))
        base = base.resize((self.w, self.h), Image.BILINEAR)

        # text: fade in, hold, fade out, with a small upward slide
        fin, fout = 0.45, 0.40
        if local_t < fin:
            a = local_t / fin
        elif local_t > dur - fout:
            a = max(0.0, (dur - local_t) / fout)
        else:
            a = 1.0
        a = a * a * (3 - 2 * a)            # smoothstep

        if a > 0.002:
            slide = int((1.0 - a) * self.h * 0.022)
            ov = vis.overlay
            if slide:
                ov = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
                ov.paste(vis.overlay, (0, slide))
            if a < 0.999:
                r, g, b, al = ov.split()
                al = al.point(lambda v, f=a: int(v * f))
                ov = Image.merge("RGBA", (r, g, b, al))
            base = Image.alpha_composite(base.convert("RGBA"), ov).convert("RGB")

        if self.show_progress:
            self._draw_progress(base, global_pct)

        return base.tobytes()

    def _draw_progress(self, frame: Image.Image, pct: float) -> None:
        d = ImageDraw.Draw(frame)
        bar_h = max(3, self.h // 240)
        pad = int(self.w * 0.04)
        y = self.h - pad
        span = self.w - 2 * pad
        fill_w = max(bar_h, int(span * min(1.0, max(0.0, pct))))
        d.rounded_rectangle([pad, y, pad + fill_w, y + bar_h],
                            radius=bar_h // 2, fill=self.palette.accent)


def parse_resolution(value: str, height_hint: int | None = None) -> tuple[int, int]:
    v = (value or "1080p").strip().lower()
    if v in RESOLUTIONS:
        return RESOLUTIONS[v]
    if "x" in v:
        a, b = v.split("x", 1)
        return int(a), int(b)
    if v.isdigit():
        return int(v), int(int(v) * 9 / 16)
    return RESOLUTIONS["1080p"]
