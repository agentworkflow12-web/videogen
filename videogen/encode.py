"""ffmpeg plumbing: find a binary, pipe frames in, mux audio, report progress."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from functools import lru_cache
from pathlib import Path


def no_window() -> dict:
    """Stop console windows flashing up when the GUI build shells out."""
    if sys.platform.startswith("win"):
        return {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)}
    return {}


@lru_cache(maxsize=1)
def ffmpeg_exe() -> str:
    """Prefer a bundled/static ffmpeg, then PATH, then imageio-ffmpeg."""
    env = os.environ.get("VIDEOGEN_FFMPEG")
    if env and Path(env).is_file():
        return env

    here = Path(__file__).resolve().parent
    for cand in (here / "bin" / _exe_name("ffmpeg"),
                 here.parent / "bin" / _exe_name("ffmpeg")):
        if cand.is_file():
            return str(cand)

    p = shutil.which("ffmpeg")
    if p:
        return p

    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        pass

    raise RuntimeError(
        "ffmpeg nahi mila. Windows par `pip install imageio-ffmpeg` chalayein, "
        "ya ffmpeg install karke PATH mein daal dein.")


def _exe_name(name: str) -> str:
    return f"{name}.exe" if sys.platform.startswith("win") else name


def ffmpeg_version() -> str:
    try:
        r = subprocess.run([ffmpeg_exe(), "-version"], capture_output=True, text=True,
                           timeout=20, **no_window())
        return (r.stdout or "").splitlines()[0]
    except Exception as exc:                     # pragma: no cover
        return f"unknown ({exc})"


def encoder_args(quality: str = "balanced") -> list[str]:
    """x264 settings.  'fast' trades a little size for speed."""
    presets = {"fast": ("veryfast", 23), "balanced": ("medium", 20), "high": ("slow", 17)}
    preset, crf = presets.get(quality, presets["balanced"])
    return ["-c:v", "libx264", "-preset", preset, "-crf", str(crf),
            "-pix_fmt", "yuv420p", "-profile:v", "high", "-movflags", "+faststart",
            "-g", "60", "-tune", "film"]


class VideoPipe:
    """Opens an ffmpeg process that accepts raw RGB24 frames on stdin."""

    def __init__(self, out_path: str | Path, width: int, height: int, fps: int,
                 quality: str = "balanced", audio: str | Path | None = None,
                 threads: int | None = None):
        self.out_path = str(out_path)
        self.w, self.h, self.fps = width, height, fps
        self.frames_written = 0

        cmd = [ffmpeg_exe(), "-y", "-hide_banner", "-loglevel", "error",
               "-f", "rawvideo", "-pix_fmt", "rgb24",
               "-s", f"{width}x{height}", "-r", str(fps), "-i", "pipe:0"]
        if audio:
            cmd += ["-i", str(audio)]
        cmd += encoder_args(quality)
        if threads:
            cmd += ["-threads", str(threads)]
        if audio:
            cmd += ["-c:a", "aac", "-b:a", "192k", "-shortest"]
        cmd += [self.out_path]

        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                     **no_window())

    def write(self, frame_bytes: bytes) -> None:
        assert self.proc.stdin is not None
        self.proc.stdin.write(frame_bytes)
        self.frames_written += 1

    def close(self) -> None:
        if self.proc.stdin:
            try:
                self.proc.stdin.close()
            except BrokenPipeError:
                pass
        err = b""
        if self.proc.stderr:
            err = self.proc.stderr.read()
            self.proc.stderr.close()
        code = self.proc.wait()
        if code != 0:
            raise RuntimeError("ffmpeg fail hua:\n" + err.decode("utf-8", "replace")[-2500:])

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        if exc_type is None:
            self.close()
        else:
            try:
                self.proc.kill()
            except Exception:
                pass


def probe_duration(path: str | Path) -> float:
    exe = ffmpeg_exe()
    ffprobe = str(Path(exe).with_name(_exe_name("ffprobe")))
    if not Path(ffprobe).is_file():
        ffprobe = shutil.which("ffprobe") or ""
    if not ffprobe:
        return 0.0
    r = subprocess.run(
        [ffprobe, "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", str(path)],
        capture_output=True, text=True, **no_window())
    try:
        return float((r.stdout or "0").strip() or 0)
    except ValueError:
        return 0.0


def extract_thumbnail(video: str | Path, out: str | Path, at: float = 1.0) -> None:
    subprocess.run([ffmpeg_exe(), "-y", "-hide_banner", "-loglevel", "error",
                    "-ss", f"{at}", "-i", str(video), "-frames:v", "1", str(out)],
                   check=False, **no_window())
