"""Script parsing.

Accepts a plain ``.txt`` script or a structured ``.json`` script and turns it
into a list of :class:`Scene` objects.

Text format
-----------
::

    # theme: midnight
    # title: Meri Pehli Movie
    # lang: ur

    [scene] Pehla jumla yahan likhein.
    [sfx: whoosh]
    [scene] Doosra jumla.
    [pause: 1.5]

Directives (``# key: value``) set project defaults.  Markers at the start of a
line control one scene:

``[scene] text``   a narration scene (also the default for bare lines)
``[title] text``   a full-screen title card
``[outro] text``   a closing card
``[sfx: name]``    attach a sound effect to the current scene
``[pause: 1.2]``   extra seconds of silence after the current scene
``[lang: ur]``     force the voice/language for the current scene
``[theme: name]``  palette override for the current scene
``[hold: 2.0]``    minimum seconds the scene stays on screen
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

DIRECTIVE_RE = re.compile(r"^\s*#\s*([A-Za-z_]+)\s*:\s*(.+?)\s*$")
MARKER_RE = re.compile(r"^\s*\[([A-Za-z_]+)\s*(?::\s*([^\]]*))?\]\s*(.*)$")

VALID_KINDS = {"scene", "title", "outro"}


@dataclass
class Scene:
    text: str
    kind: str = "scene"                 # scene | title | outro
    lang: str | None = None
    theme: str | None = None
    sfx: list[str] = field(default_factory=list)
    pause: float = 0.0
    hold: float = 0.0
    # filled in by the pipeline
    audio_path: str | None = None
    start: float = 0.0
    duration: float = 0.0


@dataclass
class Project:
    title: str = "Untitled"
    scenes: list[Scene] = field(default_factory=list)
    theme: str | None = None
    lang: str | None = None
    voice: str | None = None
    music: str = "soft"

    @property
    def text(self) -> str:
        return "\n".join(s.text for s in self.scenes)


class ScriptError(ValueError):
    pass


def _apply_directive(proj: Project, key: str, value: str) -> None:
    key = key.lower()
    if key == "title":
        proj.title = value
    elif key == "theme":
        proj.theme = value
    elif key == "lang":
        proj.lang = value
    elif key == "voice":
        proj.voice = value
    elif key == "music":
        proj.music = value
    # unknown directives are ignored on purpose


def parse_text(raw: str, *, default_lang: str | None = None) -> Project:
    proj = Project(lang=default_lang)
    current: Scene | None = None

    for line in raw.splitlines():
        if not line.strip():
            continue

        m = DIRECTIVE_RE.match(line)
        if m:
            _apply_directive(proj, m.group(1), m.group(2))
            continue
        if line.lstrip().startswith("#"):
            continue  # plain comment

        mk = MARKER_RE.match(line)
        if mk:
            name = mk.group(1).lower()
            arg = (mk.group(2) or "").strip()
            rest = mk.group(3).strip()

            if name in VALID_KINDS:
                current = Scene(text=rest or arg, kind=name)
                proj.scenes.append(current)
                continue
            if current is None:
                current = Scene(text="", kind="scene")
                proj.scenes.append(current)

            if name == "sfx":
                current.sfx += [a.strip() for a in re.split(r"[,+]", arg) if a.strip()]
            elif name == "pause":
                try:
                    current.pause = max(0.0, float(arg))
                except ValueError:
                    pass
            elif name == "hold":
                try:
                    current.hold = max(0.0, float(arg))
                except ValueError:
                    pass
            elif name == "lang":
                current.lang = arg or None
            elif name == "theme":
                current.theme = arg or None
            if rest:
                current.text = (current.text + " " + rest).strip()
            continue

        # bare line -> its own scene
        current = Scene(text=line.strip(), kind="scene")
        proj.scenes.append(current)

    proj.scenes = [s for s in proj.scenes if s.text.strip() or s.kind in {"title", "outro"}]
    if not proj.scenes:
        raise ScriptError("script mein koi scene nahi mila")
    return proj


def parse_json(raw: str, *, default_lang: str | None = None) -> Project:
    data = json.loads(raw)
    if isinstance(data, list):
        data = {"scenes": data}
    if not isinstance(data, dict):
        raise ScriptError("JSON root object ya array hona chahiye")

    proj = Project(
        title=str(data.get("title", "Untitled")),
        theme=data.get("theme"),
        lang=data.get("lang", default_lang),
        voice=data.get("voice"),
        music=str(data.get("music", "soft")),
    )
    for item in data.get("scenes", []):
        if isinstance(item, str):
            proj.scenes.append(Scene(text=item))
            continue
        if not isinstance(item, dict):
            continue
        sfx = item.get("sfx") or []
        if isinstance(sfx, str):
            sfx = [sfx]
        proj.scenes.append(Scene(
            text=str(item.get("text", "")),
            kind=str(item.get("kind", "scene")),
            lang=item.get("lang"),
            theme=item.get("theme"),
            sfx=[str(s) for s in sfx],
            pause=float(item.get("pause", 0.0) or 0.0),
            hold=float(item.get("hold", 0.0) or 0.0),
        ))
    if not proj.scenes:
        raise ScriptError("JSON mein 'scenes' khali hai")
    return proj


def load(path: str | Path, *, default_lang: str | None = None) -> Project:
    p = Path(path)
    raw = p.read_text(encoding="utf-8")
    if p.suffix.lower() == ".json":
        return parse_json(raw, default_lang=default_lang)
    return parse_text(raw, default_lang=default_lang)
