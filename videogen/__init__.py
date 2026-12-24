"""videogen - script se HD video, bilkul offline, koi API key nahi.

Public entry points::

    from videogen import load, build, Options

    project = load("script.txt")
    result = build(project, Options(out="movie.mp4", resolution="1080p"))
"""
__version__ = "0.1.0"

from .pipeline import Options, Result, build, estimate          # noqa: E402
from .script import Project, Scene, ScriptError, load, parse_json, parse_text  # noqa: E402

__all__ = [
    "__version__", "Options", "Result", "build", "estimate",
    "Project", "Scene", "ScriptError", "load", "parse_json", "parse_text",
]
