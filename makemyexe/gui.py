"""MakeMyExe window: Windows 11 (Fluent) look via sv-ttk, Arabic right-to-left layout.

The build runs in a worker thread; its events come back through a queue polled by the Tk loop.
"""
from __future__ import annotations

import os
import queue
import subprocess
import threading
import tkinter as tk
import winreg
from pathlib import Path
from tkinter import filedialog, ttk

import sv_ttk

from . import core
from .support import (app_version, icon, load_settings, problem_report, resource_dir, save_settings,
                      setup_logging, t)

FONT = ("Segoe UI", 10)
FONT_TITLE = ("Segoe UI Semibold", 16)
FONT_SECTION = ("Segoe UI Semibold", 11)
TIP_BG, TIP_FG = "#C42B1C", "#FFFFFF"  # project tooltip: red, not the grey system one
# sv-ttk draws with images and exposes no colors, so plain tk widgets take these (same values as the theme).
PALETTE = {"light": {"window": "#FAFAFA", "field": "#FFFFFF", "text": "#1C1C1C"},
           "dark": {"window": "#1C1C1C", "field": "#2B2B2B", "text": "#FAFAFA"}}
MUTED_FG = {"light": "#5C5C5C", "dark": "#C8C8C8"}  # secondary text, >= 4.5:1 on the window background in each mode


# ---------------------------------------------------------------- shared widgets
def system_theme() -> str:
    """'light' or 'dark' from Windows' app mode."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return "light" if winreg.QueryValueEx(k, "AppsUseLightTheme")[0] else "dark"
    except OSError:
        return "light"


class IconImages:
    """Colored Fluent glyphs rendered to images (Pillow + Segoe Fluent Icons); empty when the font is missing."""

    def __init__(self, size: int = 16):
        self.size = size
        self.cache: dict = {}
        self.font_path = next((p for p in (Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / f
                                           for f in ("SegoeIcons.ttf", "segmdl2.ttf")) if p.is_file()), None)

    def get(self, name: str):
        if name in self.cache:
            return self.cache[name]
        img = None
        if self.font_path:
            from PIL import Image, ImageDraw, ImageFont, ImageTk
            glyph, color, _ = icon(name)
            s = self.size * 2
            im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
            f = ImageFont.truetype(str(self.font_path), int(s * 0.8))
            ImageDraw.Draw(im).text((s / 2, s / 2), glyph, font=f, fill=color, anchor="mm")
            img = ImageTk.PhotoImage(im.resize((self.size, self.size), Image.LANCZOS))
        self.cache[name] = img
        return img


class Tooltip:
    """Red tooltip shown after a short hover."""

    def __init__(self, widget: tk.Widget, text: str):
        self.widget, self.text, self.tip, self.job = widget, text, None, None
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")

    def _schedule(self, _e=None):
        self.job = self.widget.after(500, self._show)

    def _show(self):
        if self.tip:
            return
        x = self.widget.winfo_rootx() + self.widget.winfo_width()
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4
        self.tip = tw = tk.Toplevel(self.widget)
        tw.wm_overrideredirect(True)
        tk.Label(tw, text=self.text, bg=TIP_BG, fg=TIP_FG, font=("Segoe UI", 9), justify="right",
                 wraplength=360, padx=8, pady=4, bd=0).pack()
        tw.update_idletasks()
        tw.wm_geometry(f"+{max(0, x - tw.winfo_width())}+{y}")

    def _hide(self, _e=None):
        if self.job:
            self.widget.after_cancel(self.job)
            self.job = None
        if self.tip:
            self.tip.destroy()
            self.tip = None


def section(parent, title_key: str, icon_name: str, images: IconImages) -> ttk.Frame:
    """A framed section with a colored icon and a right-aligned title; returns the inner frame."""
    outer = ttk.Frame(parent, style="Card.TFrame", padding=(16, 12))
    head = ttk.Frame(outer)
    head.pack(fill="x", pady=(0, 8))
    ttk.Label(head, image=images.get(icon_name), style="TLabel").pack(side="right", padx=(8, 0))
    ttk.Label(head, text=t(title_key), font=FONT_SECTION, style="TLabel").pack(side="right")
    body = ttk.Frame(outer)
    body.pack(fill="both", expand=True)
    body.columnconfigure(1, weight=1)
    outer.pack(fill="x", padx=16, pady=(0, 12))
    return body


# ---------------------------------------------------------------- main window
class App:
    """The main window: project fields, options, stage list, live log and result."""

    def __init__(self, root: tk.Tk):
        self.root = root
        self.settings = load_settings()
        self.images = IconImages(round(16 * root.winfo_fpixels("1i") / 96))  # 16 px at 100 %, scaled with DPI
        self.events: queue.Queue = queue.Queue()
        self.runner: core.Runner | None = None
        self.last_exe: str | None = None
        self.vars = {
            "script": tk.StringVar(), "python": tk.StringVar(), "name": tk.StringVar(), "icon": tk.StringVar(),
            "output": tk.StringVar(value=self.settings["output_dir"]), "version": tk.StringVar(), "extra": tk.StringVar(),
            "windowed": tk.BooleanVar(value=self.settings["windowed"]),
            "onefile": tk.BooleanVar(value=self.settings["onefile"]),
            "scan": tk.BooleanVar(value=self.settings["scan_after_build"]),
            "setup": tk.BooleanVar(value=self.settings["make_setup"]),
            "add_to_path": tk.BooleanVar(value=self.settings["add_to_path"]),
            "app_version": tk.StringVar(value="1.0.0"),
        }
        self.vars["script"].trace_add("write", lambda *_: self._script_changed())
        self._build_ui()
        self.root.after(100, self._poll)

    # -------------------------------------------------- layout
    def _build_ui(self):
        r = self.root
        r.title(f"{t('app.title')} {app_version()}")
        ico = resource_dir() / "app.ico"
        if ico.is_file():
            r.iconbitmap(default=str(ico))
        r.minsize(760, 720)

        top = ttk.Frame(r, padding=(16, 16, 16, 8))
        top.pack(fill="x")
        ttk.Label(top, image=self.images.get("app")).pack(side="right", padx=(8, 0))
        ttk.Label(top, text=t("app.title"), font=FONT_TITLE).pack(side="right")
        ttk.Label(top, text=t("app.version", version=app_version()), style="Muted.TLabel").pack(side="left")
        ttk.Label(r, text=t("app.subtitle"), anchor="e", justify="right").pack(fill="x", padx=16, pady=(0, 8))

        p = section(r, "section.project", "file", self.images)
        self._path_row(p, 0, "field.script", "script", self._pick_script, "tip.script")
        self._path_row(p, 1, "field.python", "python", self._pick_python, "tip.python")
        self._entry_row(p, 2, "field.name", "name")
        self._path_row(p, 3, "field.icon", "icon", self._pick_icon)
        self._path_row(p, 4, "field.output", "output", self._pick_output)

        o = section(r, "section.options", "settings", self.images)
        self._entry_row(o, 0, "field.pyinstaller", "version", "tip.pyinstaller")
        self._entry_row(o, 1, "field.extra", "extra", "tip.extra")
        self._entry_row(o, 2, "field.app_version", "app_version", "tip.app_version")
        tips = {"scan": "tip.scan", "setup": "tip.setup", "add_to_path": "tip.add_to_path"}
        for row, group in ((3, (("opt.windowed", "windowed"), ("opt.onefile", "onefile"), ("opt.scan", "scan"))),
                           (4, (("opt.setup", "setup"), ("opt.add_to_path", "add_to_path")))):
            checks = ttk.Frame(o)
            checks.grid(row=row, column=0, columnspan=3, sticky="e", pady=(8, 0))
            for key, var in group:
                cb = ttk.Checkbutton(checks, text=t(key), variable=self.vars[var])
                cb.pack(side="right", padx=(12, 0))
                if var in tips:
                    Tooltip(cb, t(tips[var]))

        g = section(r, "section.progress", "running", self.images)
        self.stage_rows = []
        for i, key in enumerate(core.STAGES):
            row = ttk.Frame(g)
            row.grid(row=i, column=0, columnspan=3, sticky="e")
            img = ttk.Label(row, image=self.images.get("pending"), style="TLabel")
            img.pack(side="right", padx=(8, 0))
            ttk.Label(row, text=t(key), style="TLabel").pack(side="right")
            self.stage_rows.append(img)
        logf = ttk.Frame(g)
        logf.grid(row=len(core.STAGES), column=0, columnspan=3, sticky="nsew", pady=(8, 0))
        g.rowconfigure(len(core.STAGES), weight=1)
        self.log = tk.Text(logf, height=10, wrap="none", font=("Consolas", 9), relief="flat", borderwidth=0)
        sb = ttk.Scrollbar(logf, orient="vertical", command=self.log.yview)
        self.log.configure(yscrollcommand=sb.set, state="disabled")
        self.log.bind("<<ThemeChanged>>", lambda _e: self.log.after_idle(style_log, self.log), add="+")
        style_log(self.log)
        sb.pack(side="right", fill="y")
        self.log.pack(side="left", fill="both", expand=True)
        self.result = ttk.Label(g, text="", anchor="e", justify="right", style="TLabel", wraplength=680)
        self.result.grid(row=len(core.STAGES) + 1, column=0, columnspan=3, sticky="ew", pady=(8, 0))

        bar = ttk.Frame(r, padding=(16, 0, 16, 16))
        bar.pack(fill="x", side="bottom")
        self.btn_build = ttk.Button(bar, text=t("btn.build"), image=self.images.get("build"), compound="right",
                                    style="Accent.TButton", command=self.start_build)
        self.btn_build.pack(side="right")
        Tooltip(self.btn_build, t("tip.build"))
        self.btn_stop = ttk.Button(bar, text=t("btn.stop"), image=self.images.get("stop"), compound="right",
                                   command=self.stop_build, state="disabled")
        self.btn_stop.pack(side="right", padx=(0, 8))
        self.btn_open = ttk.Button(bar, text=t("btn.open_output"), image=self.images.get("folder"), compound="right",
                                   command=self.open_output, state="disabled")
        self.btn_open.pack(side="right", padx=(0, 8))
        rep = ttk.Button(bar, text=t("btn.report"), image=self.images.get("report"), compound="right",
                         command=self.copy_report)
        rep.pack(side="left")
        Tooltip(rep, t("tip.report"))
        ttk.Button(bar, text=t("btn.settings"), image=self.images.get("settings"), compound="right",
                   command=self.open_settings).pack(side="left", padx=(8, 0))

    def _entry_row(self, parent, row, label_key, var, tip_key=None):
        lab = ttk.Label(parent, text=t(label_key), style="TLabel", anchor="e")
        lab.grid(row=row, column=2, sticky="e", padx=(8, 0), pady=4)
        ent = ttk.Entry(parent, textvariable=self.vars[var])
        ent.grid(row=row, column=0, columnspan=2, sticky="ew", pady=4)
        if tip_key:
            Tooltip(lab, t(tip_key))
        return ent

    def _path_row(self, parent, row, label_key, var, picker, tip_key=None):
        lab = ttk.Label(parent, text=t(label_key), style="TLabel", anchor="e")
        lab.grid(row=row, column=2, sticky="e", padx=(8, 0), pady=4)
        ttk.Entry(parent, textvariable=self.vars[var]).grid(row=row, column=1, sticky="ew", pady=4)
        ttk.Button(parent, text=t("btn.browse"), image=self.images.get("folder"), compound="right",
                   command=picker).grid(row=row, column=0, sticky="w", padx=(0, 8), pady=4)
        if tip_key:
            Tooltip(lab, t(tip_key))

    # -------------------------------------------------- pickers
    def _pick_script(self):
        f = filedialog.askopenfilename(title=t("dialog.pick_script"),
                                       filetypes=[("Python / spec", "*.py *.pyw *.spec"), ("*", "*.*")])
        if f:
            self.vars["script"].set(f)

    def _pick_python(self):
        f = filedialog.askopenfilename(title=t("dialog.pick_python"), filetypes=[("python.exe", "python.exe")])
        if f:
            self.vars["python"].set(f)

    def _pick_icon(self):
        f = filedialog.askopenfilename(title=t("dialog.pick_icon"), filetypes=[("ico", "*.ico")])
        if f:
            self.vars["icon"].set(f)

    def _pick_output(self):
        d = filedialog.askdirectory(title=t("dialog.pick_output"))
        if d:
            self.vars["output"].set(d)

    def _script_changed(self):
        """Fills the name, environment and PyInstaller version from the chosen script."""
        s = Path(self.vars["script"].get())
        if not s.is_file():
            return
        if not self.vars["name"].get():
            self.vars["name"].set(core.default_name(s))
        py = core.find_project_python(s)
        if py and not self.vars["python"].get():
            self.vars["python"].set(str(py))
        if not self.vars["version"].get():
            v = core.installed_pyinstaller(py) if py else ""
            self.vars["version"].set(v or self.settings["pyinstaller_version"])

    # -------------------------------------------------- build
    def start_build(self):
        if self.runner:
            self._set_result(t("err.busy"), "warning")
            return
        s = self.vars["script"].get().strip()
        if not s:
            self._set_result(t("err.no_script"), "fail")
            return
        if not Path(s).is_file():
            self._set_result(t("err.script_missing", path=s), "fail")
            return
        v = self.vars
        req = core.BuildRequest(
            script=Path(s), python=Path(v["python"].get()) if v["python"].get().strip() else None,
            name=v["name"].get().strip(), icon=Path(v["icon"].get()) if v["icon"].get().strip() else None,
            output_dir=Path(v["output"].get()) if v["output"].get().strip() else None,
            pyinstaller_version=v["version"].get().strip(), windowed=v["windowed"].get(), onefile=v["onefile"].get(),
            scan=v["scan"].get(), extra_args=_split_args(v["extra"].get()),
            base_python=self.settings["base_python"], default_version=self.settings["pyinstaller_version"],
            make_setup=v["setup"].get(), app_version=v["app_version"].get().strip(),
            publisher=self.settings["publisher"], add_to_path=v["add_to_path"].get(), iscc=self.settings["iscc_path"],
        )
        for img in self.stage_rows:
            img.configure(image=self.images.get("pending"))
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")
        self._set_result("", None)
        self.runner = core.Runner(self._emit)
        self.btn_build.configure(state="disabled")
        self.btn_stop.configure(state="normal")
        self.btn_open.configure(state="disabled")
        threading.Thread(target=core.run_build, args=(req, self._emit, self.runner), daemon=True).start()

    def stop_build(self):
        if self.runner:
            self.runner.stop()

    def _emit(self, kind, **data):
        self.events.put((kind, data))

    def _poll(self):
        try:
            while True:
                kind, d = self.events.get_nowait()
                if kind == "line":
                    self.log.configure(state="normal")
                    self.log.insert("end", d["text"] + "\n")
                    self.log.see("end")
                    self.log.configure(state="disabled")
                elif kind == "stage":
                    name = {"running": "running", "done": "ok", "failed": "fail", "skipped": "ok"}[d["state"]]
                    self.stage_rows[d["n"] - 1].configure(image=self.images.get(name))
                elif kind == "result":
                    self._finish(d)
        except queue.Empty:
            pass
        self.root.after(100, self._poll)

    def _finish(self, d):
        self.runner = None
        self.btn_build.configure(state="normal")
        self.btn_stop.configure(state="disabled")
        if not d["ok"]:
            msg = t("result.stopped") if d["detail"] == "stopped" else t("result.failed", error=d["detail"])
            self._set_result(msg, "fail")
            return
        self.last_exe = d["exe"]
        self.btn_open.configure(state="normal")
        scan = {"clean": t("result.clean"), "threat": t("result.threat", detail=d["detail"]),
                "error": t("result.scan_error"), "skipped": t("result.scan_skipped")}[d["scan"]]
        text = t("result.ok", path=d["exe"])
        if d.get("setup"):
            text += "\n" + t("result.setup", path=d["setup"])
        self._set_result(text + "\n" + scan,
                         {"clean": "ok", "threat": "fail", "error": "warning", "skipped": "warning"}[d["scan"]])

    def _set_result(self, text, icon_name):
        self.result.configure(text=text, image=self.images.get(icon_name) if icon_name else "", compound="right")

    def open_output(self):
        if self.last_exe:
            subprocess.Popen(["explorer", "/select,", self.last_exe])

    def copy_report(self):
        self.root.clipboard_clear()
        self.root.clipboard_append(problem_report())
        self._set_result(t("report.copied"), "report")

    # -------------------------------------------------- settings
    def open_settings(self):
        SettingsDialog(self)


class SettingsDialog:
    """Settings window: values are saved to %APPDATA%\\MakeMyExe\\settings.json and used at once."""

    def __init__(self, app: App):
        self.app = app
        st = app.settings
        w = self.win = tk.Toplevel(app.root)
        w.title(t("settings.title"))
        w.configure(bg=PALETTE[current_mode()]["window"])  # plain Toplevel is light grey in dark mode
        w.transient(app.root)
        w.grab_set()
        w.resizable(False, False)
        body = section(w, "settings.title", "settings", app.images)
        body.master.pack_configure(pady=12)
        self.v = {
            "base_python": tk.StringVar(value=st["base_python"]),
            "pyinstaller_version": tk.StringVar(value=st["pyinstaller_version"]),
            "output_dir": tk.StringVar(value=st["output_dir"]),
            "theme": tk.StringVar(value=st["theme"]),
            "windowed": tk.BooleanVar(value=st["windowed"]),
            "onefile": tk.BooleanVar(value=st["onefile"]),
            "scan_after_build": tk.BooleanVar(value=st["scan_after_build"]),
            "make_setup": tk.BooleanVar(value=st["make_setup"]),
            "add_to_path": tk.BooleanVar(value=st["add_to_path"]),
            "publisher": tk.StringVar(value=st["publisher"]),
            "iscc_path": tk.StringVar(value=st["iscc_path"]),
        }
        rows = (("settings.base_python", "base_python"), ("settings.default_version", "pyinstaller_version"),
                ("settings.default_output", "output_dir"), ("settings.publisher", "publisher"),
                ("settings.iscc", "iscc_path"))
        for i, (key, var) in enumerate(rows):
            ttk.Label(body, text=t(key), style="TLabel").grid(row=i, column=2, sticky="e", padx=(8, 0), pady=4)
            ttk.Entry(body, textvariable=self.v[var], width=40).grid(row=i, column=0, columnspan=2, sticky="ew", pady=4)
        th = len(rows)
        ttk.Label(body, text=t("settings.theme"), style="TLabel").grid(row=th, column=2, sticky="e", padx=(8, 0), pady=4)
        self.theme_names = {k: t(f"settings.theme.{k}") for k in ("system", "light", "dark")}
        combo = ttk.Combobox(body, state="readonly", values=list(self.theme_names.values()), justify="right")
        combo.set(self.theme_names.get(st["theme"], self.theme_names["system"]))
        combo.grid(row=th, column=0, columnspan=2, sticky="ew", pady=4)
        self.combo = combo
        for i, (key, var) in enumerate((("opt.windowed", "windowed"), ("opt.onefile", "onefile"),
                                        ("opt.scan", "scan_after_build"), ("opt.setup", "make_setup"),
                                        ("opt.add_to_path", "add_to_path"))):
            ttk.Checkbutton(body, text=t(key), variable=self.v[var]).grid(row=th + 1 + i, column=0, columnspan=3, sticky="e", pady=4)
        bar = ttk.Frame(w, padding=(16, 0, 16, 16))
        bar.pack(fill="x")
        ttk.Button(bar, text=t("btn.save"), style="Accent.TButton", command=self.save).pack(side="right")
        ttk.Button(bar, text=t("btn.cancel"), command=w.destroy).pack(side="right", padx=(0, 8))

    def save(self):
        values = {k: v.get() for k, v in self.v.items()}
        chosen = self.combo.get()
        values["theme"] = next((k for k, n in self.theme_names.items() if n == chosen), "system")
        save_settings(values)
        self.app.settings = load_settings()
        apply_theme(self.app.settings["theme"])
        self.app._set_result(t("settings.saved"), "ok")
        self.win.destroy()


def _split_args(text: str) -> list:
    """Splits the extra-arguments field like a Windows command line."""
    import shlex
    return shlex.split(text, posix=False) if text.strip() else []


def apply_theme(choice: str) -> None:
    sv_ttk.set_theme(system_theme() if choice == "system" else choice)
    style = ttk.Style()
    for name in ("TLabel", "TButton", "TCheckbutton", "TEntry", "Card.TLabel"):
        style.configure(name, font=FONT)
    style.configure("Muted.TLabel", font=FONT, foreground=MUTED_FG[current_mode()])


def current_mode() -> str:
    """The active sv-ttk mode, 'light' or 'dark'."""
    return "dark" if sv_ttk.get_theme() == "dark" else "light"


def style_log(text: tk.Text) -> None:
    """Gives the plain tk.Text log the current theme's field colors and a 1px border (tk widgets ignore ttk themes)."""
    mode = current_mode()
    bg, fg, border = PALETTE[mode]["field"], PALETTE[mode]["text"], MUTED_FG[mode]
    text.configure(bg=bg, fg=fg, insertbackground=fg, highlightthickness=1, highlightbackground=border,
                   highlightcolor=border)


def dpi_aware() -> None:
    """Per-monitor DPI awareness: crisp text on scaled screens, and window sizes in real pixels."""
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except (AttributeError, OSError):
        pass


def main() -> int:
    dpi_aware()
    log = setup_logging()
    log.info("GUI start %s", app_version())
    root = tk.Tk()
    apply_theme(load_settings()["theme"])
    App(root)
    root.mainloop()
    return 0
