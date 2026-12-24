"""Visual themes: palettes + background styles used by the renderer."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Palette:
    name: str
    top: tuple[int, int, int]
    bottom: tuple[int, int, int]
    accent: tuple[int, int, int]
    accent2: tuple[int, int, int]
    text: tuple[int, int, int] = (255, 255, 255)
    subtext: tuple[int, int, int] = (214, 222, 240)

    @property
    def accents(self) -> tuple[tuple[int, int, int], ...]:
        return (self.accent, self.accent2)


PALETTES: dict[str, Palette] = {
    "midnight": Palette("midnight", (7, 10, 28), (26, 22, 64), (120, 140, 255), (190, 110, 255)),
    "sunset": Palette("sunset", (32, 10, 24), (120, 38, 40), (255, 138, 92), (255, 72, 128)),
    "forest": Palette("forest", (6, 22, 18), (18, 58, 44), (96, 232, 168), (180, 255, 120)),
    "ocean": Palette("ocean", (4, 18, 34), (10, 62, 92), (86, 204, 255), (140, 255, 224)),
    "mono": Palette("mono", (10, 10, 12), (30, 30, 34), (235, 235, 240), (170, 170, 180)),
    "royal": Palette("royal", (16, 8, 36), (56, 24, 96), (255, 200, 96), (255, 120, 200)),
    "desert": Palette("desert", (40, 24, 12), (110, 70, 32), (255, 196, 110), (255, 130, 80)),
    "paper": Palette("paper", (246, 243, 236), (226, 220, 208), (28, 28, 34), (120, 90, 60),
                     text=(22, 22, 28), subtext=(70, 70, 82)),
    "neon": Palette("neon", (6, 4, 16), (18, 6, 40), (0, 255, 214), (255, 0, 190)),
}

DEFAULT_PALETTE = "midnight"


def get_palette(name: str | None) -> Palette:
    if not name:
        return PALETTES[DEFAULT_PALETTE]
    return PALETTES.get(name.strip().lower(), PALETTES[DEFAULT_PALETTE])


def list_palettes() -> list[str]:
    return sorted(PALETTES)
