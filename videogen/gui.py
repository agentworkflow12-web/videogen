"""Optional Tkinter window: paste a script, press one button, get an MP4."""
from __future__ import annotations

import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from . import audio as A
from . import script as S
from .pipeline import Options, build
from .render import RESOLUTIONS
from .theme import list_palettes

LANGS = [("Urdu", "ur"), ("English", "en"), ("Hindi", "hi"), ("Arabic", "ar"),
         ("Persian", "fa"), ("Bengali", "bn"), ("Punjabi", "pa"), ("Tamil", "ta"),
         ("Turkish", "tr"), ("Spanish", "es"), ("French", "fr"), ("German", "de"),
         ("Chinese", "zh"), ("Japanese", "ja"), ("Russian", "ru"), ("Auto", "")]

SAMPLE = """# title: Meri Pehli Movie
[title] Meri Pehli Movie
[sfx: riser]
[scene] Aaj main aap ko ek nayi cheez dikhata hoon.
[sfx: whoosh]
[scene] Yeh video poori tarah aap ke computer par bani hai.
[scene] Koi internet, koi subscription, koi API key nahi.
[sfx: chime]
[outro] Shukriya.
"""


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        root.title("VideoGen - script se video")
        root.geometry("880x680")
        root.minsize(720, 560)

        self.q: queue.Queue = queue.Queue()
        self.worker: threading.Thread | None = None

        outer = ttk.Frame(root, padding=12)
        outer.pack(fill="both", expand=True)

        ttk.Label(outer, text="Script", font=("Segoe UI", 11, "bold")).pack(anchor="w")
        self.text = tk.Text(outer, height=16, wrap="word", undo=True,
                            font=("Segoe UI", 11), relief="solid", borderwidth=1)
        self.text.pack(fill="both", expand=True, pady=(4, 8))
        self.text.insert("1.0", SAMPLE)

        row = ttk.Frame(outer)
        row.pack(fill="x", pady=4)

        self.lang = tk.StringVar(value="ur")
        ttk.Label(row, text="Zuban").pack(side="left")
        ttk.Combobox(row, textvariable=self.lang, width=10, state="readonly",
                     values=[f"{n} ({c or 'auto'})" for n, c in LANGS]).pack(side="left", padx=(4, 14))

        self.res = tk.StringVar(value="1080p")
        ttk.Label(row, text="Quality").pack(side="left")
        ttk.Combobox(row, textvariable=self.res, width=9, state="readonly",
                     values=list(RESOLUTIONS)).pack(side="left", padx=(4, 14))

        self.theme = tk.StringVar(value="midnight")
        ttk.Label(row, text="Theme").pack(side="left")
        ttk.Combobox(row, textvariable=self.theme, width=10, state="readonly",
                     values=list_palettes()).pack(side="left", padx=(4, 14))

        self.music = tk.StringVar(value="soft")
        ttk.Label(row, text="Music").pack(side="left")
        ttk.Combobox(row, textvariable=self.music, width=8, state="readonly",
                     values=A.music_styles()).pack(side="left", padx=(4, 0))

        row2 = ttk.Frame(outer)
        row2.pack(fill="x", pady=4)
        self.gender = tk.StringVar(value="male")
        ttk.Label(row2, text="Awaaz").pack(side="left")
        ttk.Radiobutton(row2, text="Mard", variable=self.gender, value="male").pack(side="left")
        ttk.Radiobutton(row2, text="Aurat", variable=self.gender, value="female").pack(side="left", padx=(0, 16))

        self.target = tk.StringVar(value="")
        ttk.Label(row2, text="Length (sec, khali chhorein)").pack(side="left")
        ttk.Entry(row2, textvariable=self.target, width=8).pack(side="left", padx=4)

        btns = ttk.Frame(outer)
        btns.pack(fill="x", pady=(10, 4))
        self.go = ttk.Button(btns, text="Video banayein", command=self.start)
        self.go.pack(side="left")
        ttk.Button(btns, text="Script load...", command=self.load_file).pack(side="left", padx=6)
        ttk.Button(btns, text="Save script...", command=self.save_file).pack(side="left")

        self.pb = ttk.Progressbar(outer, mode="determinate", maximum=100)
        self.pb.pack(fill="x", pady=(8, 2))
        self.status = ttk.Label(outer, text="Tayyar.", foreground="#555")
        self.status.pack(anchor="w")

        self.log = tk.Text(outer, height=6, wrap="word", state="disabled",
                           font=("Consolas", 9), relief="flat", background="#f4f4f6")
        self.log.pack(fill="both", expand=False, pady=(8, 0))

        root.after(120, self.pump)

    # ------------------------------------------------------------------
    def write_log(self, msg: str) -> None:
        self.log.configure(state="normal")
        self.log.insert("end", msg + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def load_file(self) -> None:
        p = filedialog.askopenfilename(
            filetypes=[("Script", "*.txt *.json"), ("All files", "*.*")])
        if not p:
            return
        self.text.delete("1.0", "end")
        self.text.insert("1.0", Path(p).read_text(encoding="utf-8"))

    def save_file(self) -> None:
        p = filedialog.asksaveasfilename(defaultextension=".txt",
                                         filetypes=[("Script", "*.txt")])
        if p:
            Path(p).write_text(self.text.get("1.0", "end"), encoding="utf-8")

    def _lang_code(self) -> str | None:
        raw = self.lang.get()
        if "(" in raw:
            code = raw.split("(")[-1].rstrip(")")
            return None if code == "auto" else code
        return raw or None

    def start(self) -> None:
        if self.worker and self.worker.is_alive():
            return
        out = filedialog.asksaveasfilename(
            defaultextension=".mp4", initialfile="movie.mp4",
            filetypes=[("Video", "*.mp4")])
        if not out:
            return

        raw = self.text.get("1.0", "end")
        try:
            proj = S.parse_text(raw, default_lang=self._lang_code())
        except Exception as exc:
            messagebox.showerror("Script error", str(exc))
            return

        target = None
        if self.target.get().strip():
            try:
                target = float(self.target.get().strip())
            except ValueError:
                messagebox.showwarning("Length", "Length ek number honi chahiye.")
                return

        opts = Options(
            out=out, resolution=self.res.get(), theme=self.theme.get(),
            lang=self._lang_code(), gender=self.gender.get(),
            music=self.music.get(), target_duration=target,
        )

        self.go.configure(state="disabled")
        self.pb.configure(value=0)
        self.status.configure(text="Shuru...")
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")

        self.worker = threading.Thread(target=self._run, args=(proj, opts), daemon=True)
        self.worker.start()

    def _run(self, proj, opts) -> None:
        def progress(msg: str, pct: float) -> None:
            self.q.put(("p", msg, pct))

        try:
            res = build(proj, opts, progress=progress)
            self.q.put(("done", res, None))
        except Exception as exc:
            self.q.put(("err", str(exc), None))

    def pump(self) -> None:
        try:
            while True:
                kind, a, b = self.q.get_nowait()
                if kind == "p":
                    self.pb.configure(value=b * 100)
                    self.status.configure(text=a)
                    self.write_log(f"[{b * 100:5.1f}%] {a}")
                elif kind == "done":
                    self.pb.configure(value=100)
                    self.status.configure(text=f"Tayyar: {a.path}")
                    self.write_log(f"OK -> {a.path}  ({a.duration:.0f}s, {a.frames} frames)")
                    self.go.configure(state="normal")
                    messagebox.showinfo("Tayyar", f"Video ban gayi:\n{a.path}")
                elif kind == "err":
                    self.status.configure(text="Fail")
                    self.write_log("ERROR: " + a)
                    self.go.configure(state="normal")
                    messagebox.showerror("Fail", a)
        except queue.Empty:
            pass
        self.root.after(120, self.pump)


def main() -> None:
    root = tk.Tk()
    try:
        ttk.Style().theme_use("clam")
    except tk.TclError:
        pass
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
