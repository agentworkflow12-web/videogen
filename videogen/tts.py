"""Text to speech with no paid API keys.

Backends, tried in this order when ``backend="auto"``:

``edge``   Microsoft Edge's public read-aloud endpoint (free, no key, 300+
           neural voices, native Urdu/Hindi/etc).  Needs internet.
``sapi``   Windows built-in System.Speech voices.  Fully offline.
``espeak`` espeak-ng, fully offline, robotic but covers ~100 languages.
``silent`` no voice at all: subtitles + music only.

Every backend returns a WAV path plus its real duration, so scene timing
follows the actual audio instead of a guess.
"""
from __future__ import annotations

import asyncio
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
import wave
from pathlib import Path

# ---------------------------------------------------------------------------
# language detection
# ---------------------------------------------------------------------------
_SCRIPT_HINTS = [
    ("arabic", "\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF"),
    ("devanagari", "\u0900-\u097F"),
    ("bengali", "\u0980-\u09FF"),
    ("gurmukhi", "\u0A00-\u0A7F"),
    ("gujarati", "\u0A80-\u0AFF"),
    ("tamil", "\u0B80-\u0BFF"),
    ("telugu", "\u0C00-\u0C7F"),
    ("kannada", "\u0C80-\u0CFF"),
    ("malayalam", "\u0D00-\u0D7F"),
    ("sinhala", "\u0D80-\u0DFF"),
    ("thai", "\u0E00-\u0E7F"),
    ("hebrew", "\u0590-\u05FF"),
    ("cyrillic", "\u0400-\u04FF"),
    ("greek", "\u0370-\u03FF"),
    ("cjk", "\u4E00-\u9FFF\u3040-\u30FF\uAC00-\uD7AF"),
]
_COMPILED = [(n, re.compile(f"[{r}]")) for n, r in _SCRIPT_HINTS]

# Urdu-only letters and very common Urdu words, used to tell ur from ar/fa.
_URDU_ONLY = re.compile("[\u0679\u0688\u0691\u06BA\u06BE\u06C1\u06D2\u06CC\u06AF]")
_URDU_WORDS = re.compile(
    r"\b(hai|hain|nahi|nahin|kya|kyun|aap|main|hum|tum|yeh|woh|aur|ka|ki|ke|ko|se|par|"
    r"bahut|bohat|acha|accha|theek|karo|karna|karta|karti|raha|rahi|rahe|bhi|sirf|jo|"
    r"agar|phir|abhi|yahan|wahan|mera|meri|apna|apni|koi|kuch|sab|log)\b",
    re.IGNORECASE,
)


def detect_lang(text: str, default: str | None = None) -> str:
    """Guess a BCP-47-ish language code from the writing system."""
    counts: dict[str, int] = {}
    for name, rx in _COMPILED:
        n = len(rx.findall(text))
        if n:
            counts[name] = n
    if not counts:
        return default or "en"

    script = max(counts, key=counts.get)
    if script == "arabic":
        if _URDU_ONLY.search(text) or _URDU_WORDS.search(text):
            return "ur"
        if re.search("[\u067E\u0686\u0698\u06AF]", text):   # Persian-only letters
            return "fa"
        return "ar"
    return {
        "devanagari": "hi", "bengali": "bn", "gurmukhi": "pa", "gujarati": "gu",
        "tamil": "ta", "telugu": "te", "kannada": "kn", "malayalam": "ml",
        "sinhala": "si", "thai": "th", "hebrew": "he", "cyrillic": "ru",
        "greek": "el", "cjk": "zh",
    }.get(script, default or "en")


def detect_cjk(text: str) -> str:
    if re.search("[\u3040-\u30FF]", text):
        return "ja"
    if re.search("[\uAC00-\uD7AF]", text):
        return "ko"
    return "zh"


# ---------------------------------------------------------------------------
# voice tables
# ---------------------------------------------------------------------------
# Sensible native defaults.  ``edge`` names are real ShortNames.
EDGE_DEFAULT_VOICE = {
    "ur": "ur-PK-AsadNeural", "ar": "ar-SA-HamedNeural", "fa": "fa-IR-FaridNeural",
    "hi": "hi-IN-MadhurNeural", "bn": "bn-BD-PradeepNeural", "ta": "ta-IN-ValluvarNeural",
    "te": "te-IN-MohanNeural", "ml": "ml-IN-MidhunNeural", "kn": "kn-IN-GaganNeural",
    "gu": "gu-IN-NiranjanNeural", "mr": "mr-IN-ManoharNeural", "pa": "pa-IN-OjasNeural",
    "en": "en-US-AndrewNeural", "zh": "zh-CN-YunxiNeural", "ja": "ja-JP-KeitaNeural",
    "ko": "ko-KR-InJoonNeural", "ru": "ru-RU-DmitryNeural", "es": "es-ES-AlvaroNeural",
    "fr": "fr-FR-HenriNeural", "de": "de-DE-ConradNeural", "it": "it-IT-DiegoNeural",
    "pt": "pt-BR-AntonioNeural", "tr": "tr-TR-AhmetNeural", "id": "id-ID-ArdiNeural",
    "vi": "vi-VN-NamMinhNeural", "th": "th-TH-NiwatNeural", "he": "he-IL-AvriNeural",
    "nl": "nl-NL-MaartenNeural", "pl": "pl-PL-MarekNeural", "uk": "uk-UA-OstapNeural",
    "sw": "sw-KE-RafikiNeural", "ms": "ms-MY-OsmanNeural", "ta-IN": "ta-IN-ValluvarNeural",
}
FEMALE_EDGE = {"ur": "ur-PK-UzmaNeural", "en": "en-US-AvaNeural", "hi": "hi-IN-SwaraNeural"}


def _edge_voice_for(lang: str, gender: str = "male", override: str | None = None) -> str:
    if override:
        return override
    base = (lang or "en").split("-")[0].lower()
    if gender == "female" and base in FEMALE_EDGE:
        return FEMALE_EDGE[base]
    if lang in EDGE_DEFAULT_VOICE:
        return EDGE_DEFAULT_VOICE[lang]
    if base in EDGE_DEFAULT_VOICE:
        return EDGE_DEFAULT_VOICE[base]
    return EDGE_DEFAULT_VOICE["en"]


async def list_edge_voices() -> list[dict]:
    import edge_tts
    return await edge_tts.list_voices()


# ---------------------------------------------------------------------------
# audio helpers
# ---------------------------------------------------------------------------
def wav_duration(path: str | Path) -> float:
    with wave.open(str(path), "rb") as w:
        return w.getnframes() / float(w.getframerate() or 1)


def _to_wav_24k(src: Path, dst: Path) -> None:
    """Normalise any audio to 24 kHz mono 16-bit PCM WAV via ffmpeg."""
    from .encode import ffmpeg_exe, no_window
    cmd = [ffmpeg_exe(), "-y", "-loglevel", "error", "-i", str(src),
           "-ac", "1", "-ar", "24000", "-c:a", "pcm_s16le", str(dst)]
    subprocess.run(cmd, check=True, **no_window())


def _silent_wav(path: Path, seconds: float, rate: int = 24000) -> None:
    n = max(1, int(seconds * rate))
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x00\x00" * n)


# ---------------------------------------------------------------------------
# backend: edge (online, free, no key)
# ---------------------------------------------------------------------------
def _edge_say(text: str, out: Path, voice: str, rate: str, pitch: str) -> None:
    import edge_tts

    async def run() -> None:
        kwargs = {"rate": rate, "pitch": pitch}
        comm = edge_tts.Communicate(text, voice, **kwargs)
        tmp = out.with_suffix(".mp3")
        await comm.save(str(tmp))
        _to_wav_24k(tmp, out)
        tmp.unlink(missing_ok=True)

    asyncio.run(run())


# ---------------------------------------------------------------------------
# backend: Windows SAPI (offline)
# ---------------------------------------------------------------------------
def _sapi_say(text: str, out: Path, voice: str | None) -> None:
    """Windows offline voice.

    Text goes through a temp file, not stdin, and the child gets a hard
    timeout: capturing pipes from PowerShell can deadlock on Windows because
    a surviving grandchild keeps the pipe open after the parent is killed.
    """
    from .encode import no_window
    script = out.with_suffix(".ps1")
    src = out.with_suffix(".txt")
    src.write_text(text, encoding="utf-8")
    ps = (
        "Add-Type -AssemblyName System.Speech;"
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer;"
        + (f"$s.SelectVoice('{voice}');" if voice else "")
        + f"$t = Get-Content -Raw -Encoding UTF8 '{src}';"
        f"$s.SetOutputToWaveFile('{out}');"
        "$s.Speak($t);$s.Dispose()"
    )
    script.write_text(ps, encoding="utf-8-sig")
    try:
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive",
                        "-ExecutionPolicy", "Bypass", "-File", str(script)],
                       check=True, timeout=120,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **no_window())
    finally:
        script.unlink(missing_ok=True)
        src.unlink(missing_ok=True)


def sapi_voices() -> list[str]:
    if not sys.platform.startswith("win"):
        return []
    import tempfile
    from .encode import no_window
    tmp = Path(tempfile.mkdtemp(prefix="vg_sapi_")) / "voices.txt"
    ps = (
        "Add-Type -AssemblyName System.Speech;"
        "(New-Object System.Speech.Synthesis.SpeechSynthesizer).GetInstalledVoices()"
        f"|%{{$_.VoiceInfo.Name}} | Set-Content -Encoding UTF8 '{tmp}'"
    )
    try:
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                       timeout=45, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, **no_window())
        if tmp.is_file():
            return [l.strip() for l in tmp.read_text(encoding="utf-8", errors="replace").splitlines()
                    if l.strip()]
        return []
    except (OSError, subprocess.SubprocessError):
        return []
    finally:
        tmp.unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# backend: espeak-ng (offline, universal)
# ---------------------------------------------------------------------------
def espeak_exe() -> str | None:
    for name in ("espeak-ng", "espeak"):
        p = shutil.which(name)
        if p:
            return p
    return None


def _espeak_say(text: str, out: Path, lang: str) -> None:
    exe = espeak_exe()
    if not exe:
        raise RuntimeError("espeak-ng installed nahi hai")
    from .encode import no_window
    subprocess.run([exe, "-v", lang or "en", "-s", "160", "-w", str(out), text],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                   **no_window())


# ---------------------------------------------------------------------------
# public API
# ---------------------------------------------------------------------------
class Speaker:
    """Renders narration to WAV files."""

    def __init__(self, backend: str = "auto", voice: str | None = None,
                 gender: str = "male", rate: str = "+0%", pitch: str = "+0Hz",
                 workdir: str | Path | None = None):
        self.voice = voice
        self.gender = gender
        self.rate = rate
        self.pitch = pitch
        self.workdir = Path(workdir or tempfile.mkdtemp(prefix="vg_tts_"))
        self.workdir.mkdir(parents=True, exist_ok=True)
        self.backend = self._pick(backend)
        self._cache: dict[str, Path] = {}
        self._n = 0

    def _pick(self, want: str) -> str:
        if want and want != "auto":
            return want
        try:
            import edge_tts  # noqa: F401
            return "edge"
        except ImportError:
            pass
        if sys.platform.startswith("win") and sapi_voices():
            return "sapi"
        if espeak_exe():
            return "espeak"
        return "silent"

    def say(self, text: str, lang: str | None = None, tag: str | None = None) -> tuple[Path, float]:
        """Return (wav_path, duration_seconds)."""
        text = (text or "").strip()
        lang = lang or detect_lang(text)
        if lang == "zh":
            lang = detect_cjk(text)

        key = f"{tag or self._n}|{lang}|{text}"
        if key in self._cache:
            p = self._cache[key]
            return p, wav_duration(p)

        self._n += 1
        out = self.workdir / f"line_{self._n:04d}.wav"

        if not text or self.backend == "silent":
            _silent_wav(out, max(0.4, len(text) / 14.0))
            self._cache[key] = out
            return out, wav_duration(out)

        try:
            if self.backend == "edge":
                v = _edge_voice_for(lang, self.gender, self.voice)
                _edge_say(text, out, v, self.rate, self.pitch)
            elif self.backend == "sapi":
                _sapi_say(text, out, self.voice)
            elif self.backend == "espeak":
                _espeak_say(text, out, lang)
            else:
                raise RuntimeError(f"unknown backend {self.backend}")
        except Exception:
            # graceful degradation, never crash the whole render
            if self.backend != "edge":
                _silent_wav(out, max(0.6, len(text) / 14.0))
            else:
                try:
                    if espeak_exe():
                        _espeak_say(text, out, lang)
                    else:
                        _silent_wav(out, max(0.6, len(text) / 14.0))
                except Exception:
                    _silent_wav(out, max(0.6, len(text) / 14.0))

        if not out.exists() or out.stat().st_size < 200:
            _silent_wav(out, max(0.6, len(text) / 14.0))
        self._cache[key] = out
        return out, wav_duration(out)


def describe_backend(name: str) -> str:
    return {
        "edge": "Microsoft Edge neural voices (free, no API key, internet chahiye)",
        "sapi": "Windows built-in voices (offline)",
        "espeak": "espeak-ng (offline, robotic)",
        "silent": "koi awaaz nahi, sirf subtitles aur music",
    }.get(name, name)
