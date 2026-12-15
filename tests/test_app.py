"""Tests for the app package: strings, icons, settings, report scrubbing, PyInstaller arguments, CLI splitting."""
import json
import re
from pathlib import Path

import pytest

from makemyexe import cli, core, support

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "makemyexe"


@pytest.fixture(autouse=True)
def isolated_dirs(tmp_path, monkeypatch):
    """Settings and data go to temporary folders, never to the real %APPDATA% / %LOCALAPPDATA%."""
    monkeypatch.setenv("MAKEMYEXE_CONFIG", str(tmp_path / "cfg"))
    monkeypatch.setenv("MAKEMYEXE_DATA", str(tmp_path / "data"))


def test_every_string_key_used_in_code_exists():
    strings = json.loads((PKG / "locales" / "ar.json").read_text(encoding="utf-8"))
    used = set()
    for f in PKG.glob("*.py"):
        used |= set(re.findall(r"""\bt\(\s*["']([a-z_.]+)["']""", f.read_text(encoding="utf-8")))
    used |= set(core.STAGES)
    missing = sorted(k for k in used if k not in strings)
    assert not missing, missing


def test_no_eastern_arabic_digits_in_ui_strings():
    text = (PKG / "locales" / "ar.json").read_text(encoding="utf-8")
    assert not re.search(r"[٠-٩۰-۹]", text)


def test_t_formats_and_falls_back_to_key():
    assert support.t("app.version", version="1.2.3").endswith("1.2.3")
    assert support.t("no.such.key") == "no.such.key"


def test_every_icon_has_its_own_color_and_a_glyph():
    data = json.loads((PKG / "icons" / "icons.json").read_text(encoding="utf-8"))
    for name, entry in data.items():
        if name.startswith("_"):
            continue
        glyph, color, font = support.icon(name)
        assert len(glyph) == 1 and re.fullmatch(r"#[0-9A-Fa-f]{6}", color), name
        assert font == "Segoe Fluent Icons"


def test_settings_defaults_save_and_reload():
    st = support.load_settings()
    assert st == support.defaults()
    st["windowed"] = False
    st["unknown_key"] = 1
    support.save_settings(st)
    again = support.load_settings()
    assert again["windowed"] is False
    assert "unknown_key" not in again


def test_broken_settings_file_falls_back_to_defaults():
    path = support.config_dir() / "settings.json"
    path.parent.mkdir(parents=True)
    path.write_text("{not json", encoding="utf-8")
    assert support.load_settings() == support.defaults()


def test_scrub_removes_home_and_user(monkeypatch):
    home = str(Path.home())
    assert home not in support.scrub(f"error in {home}\\x.py")


def test_pyinstaller_args_for_script(tmp_path):
    s = tmp_path / "app.py"
    s.write_text("", encoding="utf-8")
    req = core.BuildRequest(script=s, name="App", windowed=True, onefile=True, extra_args=["--log-level", "WARN"])
    args = core.pyinstaller_args(req, tmp_path / "w")
    assert args[:2] == ["-m", "PyInstaller"]
    assert "--onefile" in args and "--windowed" in args
    assert args[args.index("--name") + 1] == "App"
    assert args[-3:] == ["--log-level", "WARN", str(s)]
    assert core.output_path(req) == tmp_path / "dist" / "App.exe"


def test_pyinstaller_args_for_spec_skip_layout_options(tmp_path):
    s = tmp_path / "app.spec"
    s.write_text("", encoding="utf-8")
    args = core.pyinstaller_args(core.BuildRequest(script=s), tmp_path / "w")
    assert "--onefile" not in args and "--name" not in args and args[-1] == str(s)


def test_find_project_python_walks_up(tmp_path):
    py = tmp_path / ".venv" / "Scripts" / "python.exe"
    py.parent.mkdir(parents=True)
    py.write_bytes(b"")
    script = tmp_path / "src" / "pkg" / "main.py"
    script.parent.mkdir(parents=True)
    script.write_text("", encoding="utf-8")
    assert core.find_project_python(script) == py


def test_cli_passes_args_after_double_dash_to_pyinstaller(monkeypatch, tmp_path):
    seen = {}

    def fake_build(req, emit, runner=None):
        seen["req"] = req
        return {"ok": True, "exe": "x.exe", "scan": "clean", "detail": ""}

    monkeypatch.setattr(core, "run_build", fake_build)
    code = cli.main(["build", str(tmp_path / "a.py"), "--name", "N", "--no-windowed", "--", "--name", "IGNORED?", "--clean"])
    assert code == 0
    assert seen["req"].name == "N"
    assert seen["req"].windowed is False
    assert seen["req"].extra_args == ["--name", "IGNORED?", "--clean"]


def test_cli_threat_exit_code_is_2(monkeypatch, tmp_path):
    monkeypatch.setattr(core, "run_build", lambda req, emit, runner=None: {"ok": True, "exe": "x", "scan": "threat", "detail": "T"})
    assert cli.main(["build", str(tmp_path / "a.py")]) == 2


def test_version_is_three_parts():
    assert re.fullmatch(r"\d+\.\d+\.\d+", support.app_version())
