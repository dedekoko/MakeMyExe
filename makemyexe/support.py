"""Shared helpers: resource and data paths, version, UI strings t(), icon registry icon(), settings, logging.

Everything the app reads from disk goes through here so the frozen exe and the source tree behave the same.
"""
from __future__ import annotations

import json
import logging
import logging.handlers
import os
import platform
import sys
import traceback
from functools import lru_cache
from pathlib import Path

APP = "MakeMyExe"


# ---------------------------------------------------------------- paths
def resource_dir() -> Path:
    """Folder holding bundled resources: the package folder (makemyexe/) in both source and frozen runs."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
    return base / "makemyexe"


def scripts_dir() -> Path:
    """Folder with the PowerShell scripts (scripts/ of the repo, bundled as scripts/ in the exe)."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
    return base / "scripts"


def data_dir() -> Path:
    """Machine data (bootloader builds, private venvs, logs): %LOCALAPPDATA%\\MakeMyExe."""
    return Path(os.environ.get("MAKEMYEXE_DATA") or Path(os.environ.get("LOCALAPPDATA", Path.home())) / APP)


def config_dir() -> Path:
    """User settings: %APPDATA%\\MakeMyExe."""
    return Path(os.environ.get("MAKEMYEXE_CONFIG") or Path(os.environ.get("APPDATA", Path.home())) / APP)


# ---------------------------------------------------------------- version
@lru_cache(maxsize=1)
def app_version() -> str:
    """X.Y.Z from version.json (bundled next to the package in the exe)."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
    return json.loads((base / "version.json").read_text(encoding="utf-8-sig"))["version"]


# ---------------------------------------------------------------- strings
@lru_cache(maxsize=1)
def _strings() -> dict:
    return json.loads((resource_dir() / "locales" / "ar.json").read_text(encoding="utf-8-sig"))


def t(key: str, **kwargs) -> str:
    """Returns the UI string for key, formatted with kwargs. A missing key returns the key itself."""
    text = _strings().get(key, key)
    return text.format(**kwargs) if kwargs else text


# ---------------------------------------------------------------- icons
@lru_cache(maxsize=1)
def _icons() -> dict:
    return json.loads((resource_dir() / "icons" / "icons.json").read_text(encoding="utf-8-sig"))


def icon(name: str) -> tuple[str, str, str]:
    """Returns (glyph, color, font) of a registered icon. Every icon has its own color."""
    data = _icons()
    entry = data[name]
    return entry["glyph"], entry["color"], data["_font"]


# ---------------------------------------------------------------- settings
# Keys that describe this machine only; build-exe.ps1 does not copy them into the bundled defaults.
MACHINE_KEYS = ("base_python", "output_dir", "iscc_path")


def defaults() -> dict:
    """The single defaults file (makemyexe/defaults.json)."""
    return json.loads((resource_dir() / "defaults.json").read_text(encoding="utf-8-sig"))


def load_settings() -> dict:
    """Defaults overlaid with the user's saved settings (unknown keys are ignored)."""
    merged = defaults()
    path = config_dir() / "settings.json"
    if path.is_file():
        try:
            saved = json.loads(path.read_text(encoding="utf-8-sig"))
            merged.update({k: v for k, v in saved.items() if k in merged})
        except (OSError, ValueError):
            logging.getLogger(APP).warning("settings.json unreadable; using defaults")
    return merged


def save_settings(values: dict) -> None:
    """Saves the known keys; takes effect immediately for the next build."""
    known = {k: v for k, v in values.items() if k in defaults()}
    path = config_dir() / "settings.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(known, indent=2, ensure_ascii=False), encoding="utf-8")


# ---------------------------------------------------------------- logging and problem report
def log_file() -> Path:
    return data_dir() / "logs" / "makemyexe.log"


def setup_logging() -> logging.Logger:
    """Rotating log in %LOCALAPPDATA%\\MakeMyExe\\logs, plus a crash report for unhandled exceptions."""
    log = logging.getLogger(APP)
    if log.handlers:
        return log
    log_file().parent.mkdir(parents=True, exist_ok=True)
    h = logging.handlers.RotatingFileHandler(log_file(), maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(h)
    log.setLevel(logging.INFO)

    def hook(exc_type, exc, tb):
        text = "".join(traceback.format_exception(exc_type, exc, tb))
        log.error("UNHANDLED %s", text)
        crash = data_dir() / "logs" / "crash-last.txt"
        crash.write_text(text, encoding="utf-8")
        sys.__excepthook__(exc_type, exc, tb)

    sys.excepthook = hook
    return log


def scrub(text: str) -> str:
    """Removes personal paths (home folder, user name) from text that may be shared."""
    home = str(Path.home())
    user = os.environ.get("USERNAME", "")
    text = text.replace(home, "~").replace(home.replace("\\", "/"), "~")
    if len(user) > 2:
        text = text.replace(user, "<user>")
    return text


def problem_report(lines: int = 80) -> str:
    """Version, OS, Python and the end of the log, scrubbed, ready to paste."""
    tail = ""
    if log_file().is_file():
        tail = "\n".join(log_file().read_text(encoding="utf-8", errors="replace").splitlines()[-lines:])
    head = [
        f"{APP} {app_version()}",
        f"Windows {platform.version()} ({platform.machine()})",
        f"Python {platform.python_version()} frozen={getattr(sys, 'frozen', False)}",
    ]
    return scrub("\n".join(head) + "\n--- log ---\n" + tail)
