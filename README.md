# VideoGen

**Script likhein, HD video ban jaye. Koi cloud, koi subscription, koi API key nahi.**

VideoGen ek local video engine hai. Aap ek script dete hain, wo khud:
narration bolta hai, background render karta hai, sound effects banata hai,
music bed banata hai, aur sab kuch ek `.mp4` file mein encode kar deta hai.

Duniya ki har zuban likh sakte hain. Urdu Nastaliq theek se shape hoti hai
(HarfBuzz), Hindi, Arabic, Bengali, Tamil, Thai, Hebrew, Chinese, Russian,
sab. Har zuban ke liye usi zuban ki native voice use hoti hai, English accent
nahi.

![Title card](docs/screenshot-title.png)

![Narration scene](docs/screenshot-scene.png)

---

## Aik nazar mein

| Cheez | Detail |
|---|---|
| Input | `.txt` ya `.json` script |
| Output | `.mp4` (H.264 + AAC) |
| Resolution | 720p, 1080p, 1440p, 4K, vertical, square |
| Length | 1 minute se 10+ minute |
| Speed (1080p, 30fps) | ~46 frames/sec, yani 10 min video ~6-7 min mein |
| Cost | 0. Har render free. |
| API key | Koi nahi |

---

## Jaldi shuru karein

### 1. Python se chalayein

```bash
git clone <your-repo-url> videogen
cd videogen
pip install -r requirements.txt
python tools/fetch_fonts.py        # Noto fonts download (aik dafa)
python -m videogen doctor          # system check
```

### 2. Video banayein

```bash
python -m videogen examples/urdu_demo.txt -o meri_movie.mp4 --resolution 1080p
```

### 3. Ya GUI kholein

```bash
python -m videogen gui
```

### 4. Ya prebuilt exe

GitHub ke **Releases** tab se `videogen-windows.zip` download karein, unzip
karein, aur `VideoGen.exe` par double click karein. Kuch install karne ki
zaroorat nahi, ffmpeg aur saari fonts andar hain.

---

## Script format

Sab se simple form: har line ek scene hai.

```text
Aaj main aap ko ek nayi cheez dikhata hoon.
Yeh video aap ke computer par bani hai.
Koi internet nahi chahiye.
```

Thora control chahiye to markers use karein:

```text
# title: Meri Pehli Movie
# theme: midnight
# lang: ur
# music: soft

[title] میری پہلی مووی
[sfx: riser]

[scene] آج میں آپ کو ایک نئی چیز دکھاتا ہوں۔
[sfx: whoosh]

[scene] یہ ویڈیو مکمل طور پر آپ کے کمپیوٹر پر بنی ہے۔
[pause: 0.6]

[outro] شکریہ
```

### Directives (`# key: value`)

| Key | Matlab |
|---|---|
| `title` | project ka naam |
| `theme` | palette (neeche list) |
| `lang` | default zuban, e.g. `ur`, `hi`, `en` |
| `voice` | specific voice name |
| `music` | `soft`, `epic`, `sad`, `upbeat`, `none` |

### Markers

| Marker | Kaam |
|---|---|
| `[scene] text` | normal narration scene |
| `[title] text` | full screen title card |
| `[outro] text` | closing card |
| `[sfx: name]` | sound effect, ek se zyada ke liye `[sfx: whoosh,chime]` |
| `[pause: 1.5]` | scene ke baad khamoshi (seconds) |
| `[hold: 3.0]` | scene ko kam az kam itni der dikhayein |
| `[lang: hi]` | sirf is scene ki zuban badlein |
| `[theme: ocean]` | sirf is scene ka palette |

### JSON format

```json
{
  "title": "Built Without a Cloud",
  "theme": "ocean",
  "lang": "en",
  "music": "epic",
  "scenes": [
    { "kind": "title", "text": "Built Without a Cloud", "sfx": ["riser"] },
    { "text": "This entire video was rendered on a laptop.", "sfx": ["whoosh"] },
    { "text": "No cloud GPU. No subscription. No API key." },
    { "kind": "outro", "text": "Thank you." }
  ]
}
```

---

## Command line

```bash
python -m videogen build script.txt -o movie.mp4 \
    --resolution 1080p \
    --fps 30 \
    --lang ur \
    --gender female \
    --theme midnight \
    --music epic \
    --duration 300 \
    --quality balanced
```

### Ahem options

| Option | Default | Matlab |
|---|---|---|
| `--resolution` | `1080p` | `720p`, `1080p`, `1440p`, `4k`, `vertical`, `square`, ya `1920x1080` |
| `--fps` | `30` | frames per second |
| `--lang` | auto | zuban; khali chhorein to script se detect ho jati hai |
| `--gender` | `male` | `male` / `female` |
| `--rate` | `+0%` | raftaar, e.g. `+15%` tez, `-10%` aahista |
| `--pitch` | `+0Hz` | awaaz ka pitch |
| `--theme` | `midnight` | neeche list |
| `--music` | `soft` | `soft`, `epic`, `sad`, `upbeat`, `none` |
| `--duration` | auto | target length seconds mein; script khud stretch/shrink hoti hai |
| `--quality` | `balanced` | `fast` (tez), `balanced`, `high` (behtar file) |
| `--backend` | `auto` | `edge`, `sapi`, `espeak`, `silent` |

### Doosre commands

```bash
python -m videogen voices      # saari voices dekhein
python -m videogen themes      # themes aur music styles
python -m videogen sfx         # sound effects ki list
python -m videogen doctor      # system check
python -m videogen estimate script.txt    # render se pehle andaza
```

---

## Themes

`midnight`, `sunset`, `forest`, `ocean`, `mono`, `royal`, `desert`, `paper`, `neon`

## Sound effects

`whoosh`, `impact`, `chime`, `pop`, `riser`, `heartbeat`, `type`, `wind`

Saare effects numpy se synthesize hote hain. Koi sample pack, koi license
masla nahi.

---

## Awaaz (TTS) kaise kaam karti hai

Teen backends hain, `--backend` se choose karein:

| Backend | Internet | Quality | Note |
|---|---|---|---|
| `edge` (default) | Haan | Behtareen neural | Free, **koi API key nahi**. 300+ voices. |
| `sapi` | Nahi | Achi | Windows ke built-in voices, offline. |
| `espeak` | Nahi | Robotic | ~100 zubanein, offline. |
| `silent` | Nahi | — | Sirf subtitles aur music. |

`edge` Microsoft ke public read-aloud endpoint par chalta hai. Ismein signup,
key ya paisa nahi lagta. Agar aap ko **mukammal offline** chahiye to
`--backend sapi` (Windows) ya `--backend espeak` use karein.

Zuban khud detect hoti hai: Urdu script mili to `ur-PK-AsadNeural`, Hindi to
`hi-IN-MadhurNeural`, waghera. Isi liye Urdu ko English accent mein nahi
padha jata.

---

## Yeh AI hai ya nahi?

Seedhi baat: **yeh diffusion AI model nahi hai.**

Yeh ek **procedural renderer** hai. Background, gradients, particles, text
animation, sound effects aur music sab maths se generate hote hain. Narration
neural TTS se aati hai.

Fayda: 300 MB ka program, koi GPU nahi, koi 10 GB model download nahi, har
machine par chalta hai, aur 10 minute ki 1080p video 7 minute mein ban jati hai.

Nuksan: yeh Sora jaisi "text se poori duniya" wali video nahi banata. Yeh
professional motion-graphics / explainer / narration videos banata hai. Agar
aap ko real diffusion chahiye to uske liye alag se GPU aur model weights
chahiye honge, yeh tool wahan tak nahi jata.

---

## Khud build karein (exe banayein)

```bash
pip install -r requirements-dev.txt
python tools/fetch_fonts.py --all
pyinstaller videogen.spec --noconfirm
```

Output: `dist/videogen/` jismein `videogen` (CLI) aur `VideoGen` (GUI) hain.

GitHub par push karne ke baad `.github/workflows/build.yml` khud ba khud
Windows aur Linux ke liye build karta hai. Release banane ke liye:

```bash
git tag v0.1.0
git push origin v0.1.0
```

Phir zip files **Releases** mein attach ho jati hain.

---

## Kaam kaise karta hai (andar ki baat)

```
script.txt
   |
   +-- parse        -> scenes (text, lang, sfx, pause)
   |
   +-- TTS          -> har scene ki wav + asli duration
   |
   +-- timing       -> scene start/duration audio se decide hoti hai
   |
   +-- audio mix    -> voice + synthesized sfx + procedural music bed
   |
   +-- frames       -> procedural background + HarfBuzz-shaped text
   |                    (raw RGB24 seedha ffmpeg ke stdin mein)
   |
   +-- ffmpeg       -> H.264 + AAC -> movie.mp4
```

Audio pehle banti hai, phir video usi ki length par render hoti hai. Isi liye
lipsync ki tarah timing kabhi nahi bigadti.

---

## Masail (troubleshooting)

**`ffmpeg nahi mila`**
`pip install imageio-ffmpeg` chalayein. Ya ffmpeg install karke PATH mein
daal dein. Ya `VIDEOGEN_FFMPEG=/path/to/ffmpeg` set karein.

**Urdu ulte ya toote hue harf dikh rahe hain**
`python -m videogen doctor` chalayein. `Text shaping: harfbuzz` aana chahiye.
Agar `basic fallback` aata hai to `pip install --force-reinstall Pillow`
chalayein.

**Voice nahi aa rahi**
Internet check karein (`edge` backend ke liye chahiye), ya
`--backend sapi` / `--backend espeak` try karein.

**Render bohat slow hai**
`--quality fast` aur `--resolution 720p` use karein. Ya `--fps 24`.

---

## License

MIT. Noto fonts SIL Open Font License ke tehat ship hoti hain.

## Credits

Banaya gaya Base44 Superagent ke saath.
