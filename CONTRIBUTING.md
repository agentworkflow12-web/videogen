# Contributing

## Setup

```bash
pip install -r requirements-dev.txt
python tools/fetch_fonts.py --all
python -m videogen doctor
```

## Layout

| Path | Kya hai |
|---|---|
| `videogen/script.py` | script parsing (txt + json) |
| `videogen/tts.py` | zuban detection + voice backends |
| `videogen/audio.py` | procedural sfx + music + mixing |
| `videogen/render.py` | backgrounds + typography + frames |
| `videogen/encode.py` | ffmpeg plumbing |
| `videogen/pipeline.py` | sab kuch jodta hai |
| `videogen/cli.py` | command line |
| `videogen/gui.py` | Tkinter window |

## Naya sound effect add karna

`videogen/audio.py` mein ek function likhein jo `np.ndarray` (float32, mono,
24000 Hz) return kare, phir usay `SFX` dict mein daal dein. Bas.

## Nayi zuban add karna

`videogen/fonts.py` mein `_LANG_SCRIPT` aur (agar zaroorat ho)
`_LANG_FAMILY_OVERRIDE` update karein, aur `videogen/tts.py` ke
`EDGE_DEFAULT_VOICE` mein native voice daal dein.
